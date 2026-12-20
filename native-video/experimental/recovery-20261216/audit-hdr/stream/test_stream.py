"""Host-only transaction tests for timed frames and held paired output."""
import sys
import os
import json
import shutil
import tempfile
import subprocess
from pathlib import Path

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'panel'))
import test_panel as qt
from test_panel import QGuiApplication,QQmlApplicationEngine,QQuickWindow,QUrl,QObject,QTest,wait
OUT=qt.OUT.parent/'stream'
DATA=qt.DATA.parent/'afternoon'


def stage(tmp):
    material=qt.prepare(tmp,False)
    compiler=next((qt.ROOT/'.venv/lib').glob('python*/site-packages/PySide6/Qt/libexec/qmlcachegen'))
    for name in ['VideoPanel.qml','StreamFrame.qml','StreamPair.js','Harness.qml']:
        p=HERE/name
        subprocess.run([compiler,'--only-bytecode','-o',tmp/(name+'c'),p],
                       check=True,env=dict(os.environ,TMPDIR=str(tmp)))
        text=p.read_text()
        if name!='Harness.qml':
            assert not any(x in text for x in ['Window {','Constants.hdrRendering =',
                    'setHdrSurfaceFormat','setScreenAutoBrightness','setBacklightBrightness',
                    'toggle_screen','Qt.createQmlObject','open("','XMLHttpRequest'])
        text=text.replace('file:///tmp/x2v-prr-hdr/',material.as_uri()+'/')
        text=text.replace('shader.status','(Constants.failure ? ShaderEffect.Error : shader.status)')
        (tmp/name).write_text(text)
    packets=[]
    for serial in range(1,32):
        srcid=(serial-1)%9+1
        v=json.loads((DATA/('ready-%d.json'%srcid)).read_text())
        v['serial']=serial
        for k in ['base','gain']:
            dest=k+'-%d.ppm'%serial
            if serial!=16 or k!='gain':
                shutil.copyfile(DATA/v[k],material/dest)
            v[k]=dest
        packets.append(v)
    return packets


def check(tmp):
    packets=stage(tmp)
    engine=QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',qt.LutStore())
    engine.load(QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert len(engine.rootObjects())==1
    win=engine.rootObjects()[0]
    assert isinstance(win,QQuickWindow)
    channel=lambda:win.findChild(QObject,'x2vVideoPanel')
    prop=lambda k:channel().property(k)
    shown=lambda:prop('shownSerial')
    live=lambda:win.contentItem().findChildren(QObject,'x2vStreamFrame')
    released=lambda:win.property('releases').toVariant()
    events=[]
    def show(i,**kw):
        v=dict(packets[i-1],**kw)
        win.feed(json.dumps(v))
    def landed(i):
        wait(lambda:shown()==i and prop('swappedSerial')==i)
        events.append(dict(visible=i,index=prop('shownIndex'),swaps=prop('presented')))
    def off():
        wait(lambda:not live() and not shown())
    wait(lambda:channel() is not None and prop('permitted'))
    win.setProperty('hbm',False)
    show(1)
    off()
    assert released()==[1]
    win.setProperty('hbm',True)
    win.setProperty('title','playback')
    show(2)
    off()
    win.setProperty('title','fixture-video')
    wait(lambda:prop('permitted'))
    show(3)
    landed(3)
    show(4)
    show(5)
    show(6)
    landed(6)
    wait(lambda:not live(),500)
    off()
    win.setProperty('mode','paused')
    win.setProperty('epoch',2)
    show(7)
    landed(7)
    QTest.qWait(240)
    assert shown()==7
    win.clear()
    off()
    show(8,stale=True)
    off()
    show(9)
    win.clear()
    win.setProperty('epoch',3)
    show(10)
    landed(10)
    win.setProperty('clip','alternate.mov')
    off()
    show(11)
    landed(11)
    win.setProperty('mode','ended')
    off()
    show(12)
    landed(12)
    QTest.qWait(240)
    assert shown()==12
    win.setProperty('rear',False)
    off()
    show(13)
    off()
    win.setProperty('rear',True)
    show(14,hdrReady=False)
    show(15,gain='gain-3.ppm')
    off()
    show(16)
    wait(lambda:16 in released())
    off()
    show(17)
    landed(17)
    win.setProperty('ok',False)
    off()
    win.setProperty('ok',True)
    win.setProperty('mode','playing')
    win.setProperty('epoch',4)
    for i in range(18,28):
        show(i)
        QTest.qWait(2)
    landed(27)
    win.clear()
    off()
    show(28)
    win.setProperty('active',False)
    wait(lambda:channel() is None and not live())
    wait(lambda:len(released())>=28)
    assert sorted(released())==list(range(1,29)),released()
    result=dict(scope='Offscreen Qt software with synthetic video-only window and status, real B5-native published PPMs. Discrete frame sequence, not live FPS.',
                packet_count=28,release_order=released(),events=events,
                checks=['no-global-request','photo-window-refused','latest-wins','timeout',
                        'hold-pause','seek-inflight','stale-request','change-clip','hold-end',
                        'evf','invalid-pair','missing-gain','shader-error','burst','unload','exact-release'])
    print(json.dumps(result))
    (OUT/'transaction.json').write_text(json.dumps(result,indent=2)+'\n')
    win.close()
    engine.deleteLater()
    qt.QCoreApplication.sendPostedEvents(None,qt.QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    with tempfile.TemporaryDirectory(dir=OUT)as name:
        check(Path(name))
