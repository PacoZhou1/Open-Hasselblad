"""Offline Qt interaction check. No HBM call on a device."""
import os
import json
import shutil
import tempfile
import tarfile
from pathlib import Path
from test_stream import OUT,HERE,qt,QQmlApplicationEngine,QTest,QUrl,QObject,wait,QGuiApplication
from b5_panel import B5,GUI,PIN,digest,subprocess
import c2_gate
from PySide6.QtCore import Qt,QPoint
from test_b5 import prepare as prepare_provider

EVENTS=[]
def message(kind,ctx,text):
    if text.startswith(('X2V_C2_WINDOW ','X2V_C2_SWAP ')):
        EVENTS.append(json.loads(text.partition(' ')[2]))
    else:qt.messages(kind,ctx,text)


def setup(tmp, build=lambda k,b:b):
    packets,_=prepare_provider(tmp)
    m=json.loads((B5/'manifest.json').read_text())
    p=B5/m['package']
    assert digest(p.read_bytes())==PIN
    with tarfile.open(p) as arch:
        names=('main.qml','X2VMainContent.qml','VideoGallery.qml')
        original=[arch.extractfile('payload'+GUI+'/'+k).read().decode() for k in names]
        for k in ('Catalog.js','VideoPlaybackControls.qml'):
            (tmp/k).write_bytes(arch.extractfile('payload'+GUI+'/'+k).read())
    changed=[fn(txt)for fn,txt in zip((c2_gate.main,c2_gate.content,c2_gate.gallery),original)]
    changed=dict(zip(names,changed))
    for k in ('C2HdrWindow.qml','C2Surface.qml','StreamPair.js'):
        changed[k]=build(k,(HERE/k).read_bytes()).decode()
    compiler=next((qt.ROOT/'.venv/lib').glob('python*/site-packages/PySide6/Qt/libexec/qmlcachegen'))
    for k,v in changed.items():
        file=tmp/k
        file.write_text(v)
        subprocess.run([compiler,'--only-bytecode','-o',tmp/(k+'c'),file],
                       check=True,env=dict(os.environ,TMPDIR=str(tmp)))
        (tmp/(k+'c')).unlink()
    path=tmp/'C2Surface.qml'
    (tmp/'VideoGallery.qml').write_text(changed['VideoGallery.qml'].replace('import com.hasselblad.keys',''))
    path.write_text(path.read_text().replace('file:///tmp/x2v-prr-hdr/',(tmp/'material').as_uri()+'/'))
    root=tmp/'com/hasselblad'
    c=root/'constants/Constants.qml'
    c.write_text(c.read_text().replace('panelHeadRoom: 0','panelHeadRoom: 2.9565').replace('QtObject {','''QtObject {
    property size backScreenSize: Qt.size(1024,768)
    property string lutNone:"none"
    property string lutInvalidated:"invalidated"'''))
    lut=root/'luts'
    lut.mkdir()
    (lut/'qmldir').write_text('module com.hasselblad.luts\nLut 1.0 Lut.qml\n')
    shutil.copyfile(qt.RES/'62/qt/qml/com/hasselblad/luts/Lut.qml',lut/'Lut.qml')
    shutil.copyfile(qt.RES/'3/qt/qml/app/qml/components/HblLoader.qml',tmp/'HblLoader.qml')
    (tmp/'Photo.qml').write_text('import QtQuick\nItem { objectName:"simulatedPhoto" }')
    props=c2_gate.PROPS.replace('root.','main.').replace('HblmTypes.E_ScreenStatus_Off','6').replace('HblmTypes.E_ScreenStatus_Fading','5')
    h=(HERE/'C2Harness.qml').read_text().replace('// INSERT_GATE',props)
    (tmp/'Harness.qml').write_text(h)
    return packets,{k:digest(v.encode()) for k,v in changed.items()}


def check(tmp, setup=setup, extra_cases=None, output='c2.json'):
    packets,versions=setup(tmp)
    engine=QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',qt.LutStore())
    engine.load(QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert engine.rootObjects()
    win=engine.rootObjects()[0]
    v=win.property
    def put(k,n):assert win.setProperty(k,n)
    def show(n,**extra):
        p=dict(packets[n-1]);p.update(extra)
        win.snapshot(json.dumps(p))
    def shown():wait(lambda:v('swaps')>0 and v('isOwned') and v('layerVisible'),2100)
    def back():
        wait(lambda:v('released') and not v('shared') and not v('layerVisible'))
        wait(lambda:v('pageLoaded')==v('requestPhoto'))
    def ack():return v('acks').toVariant()
    wait(lambda:win.isVisible())
    show(1)
    assert ack()==[1] and not v('shared')
    put('trial',True)
    show(2)
    shown()
    assert win.isActive() and win.activeFocusItem() is not None
    for x in (58,(win.width()+176)//2,win.width()-54):
        QTest.mouseClick(win,Qt.LeftButton,Qt.NoModifier,QPoint(x,win.height()-40))
    QTest.keyClick(win,Qt.Key_A)
    actions=[v(k) for k in ('taps','seeks','returns','keys')]
    assert actions==[1,1,1,1],actions
    win.revoke()
    back()
    put('requestPhoto',True)
    wait(lambda:v('pageLoaded'))
    show(3)
    shown()
    assert not v('pageLoaded')
    put('safe',False)
    back()
    put('safe',True)
    assert v('pageLoaded') and not v('trialConflict')
    win.globals(True)
    show(4)
    QTest.qWait(40)
    assert v('shared') and not v('isOwned') and v('pageLoaded')
    win.globals(False)
    show(5)
    shown()
    put('rear',False)
    back()
    put('rear',True)
    show(6)
    shown()
    win.setPhase('playing')
    back()
    show(7)
    back()
    win.setPhase('ended')
    show(8)
    shown()
    win.globals(False)
    back()
    show(9)
    win.revoke()
    back()
    show(10)
    shown()
    put('dark',True)
    back()
    put('dark',False)
    show(11)
    shown()
    put('trial',False)
    back()
    put('trial',True)
    show(12)
    shown()
    wait(lambda:v('released'),11500)
    back()
    wait(lambda:len(ack())==12)
    assert sorted(ack())==list(range(1,13)),ack()
    assert not v('trialConflict') and v('pageLoaded')
    assert any(e.get('event')=='leave-timeout' for e in EVENTS)
    report=dict(scope='Offline software Qt, real HblLoader and VideoGallery; mocked panel, HDR metadata and album model. Inputs directed to the original window; physical focus passthrough remains untested.',
                hashes=versions,actions=actions,ack_order=ack(),checks=['off','no-preload','preloaded','owner-conflict',
                  'evf','resume','playing-refused','revoked','abort-load','screen-off','disable','timeout'],
                events=EVENTS)
    if extra_cases:
        report.update(extra_cases(win,show,shown,back,ack))
    (OUT/output).write_text(json.dumps(report,indent=2)+'\n')
    print('PASS',ack(),actions,EVENTS[-1])
    win.close()
    engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qt.qInstallMessageHandler(message)
    with tempfile.TemporaryDirectory(dir=OUT)as d:check(Path(d))
