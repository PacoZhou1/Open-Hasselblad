"""Exercise dual-window Qt lifecycle with the archived B5 output format."""
import os
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',
                  QML_XHR_ALLOW_FILE_READ='1',QML_DISABLE_DISK_CACHE='1')
import shutil
import time
from pathlib import Path
import json
import sys
import tempfile
from PySide6.QtCore import QObject,QEvent,QCoreApplication,QResource,QUrl,Qt,qInstallMessageHandler
from PySide6.QtGui import QGuiApplication,QImage
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickImageProvider,QQuickWindow
from PySide6.QtTest import QTest
from b5_panel import HERE,OUT,ROOT,COMPONENTS,subprocess,changes,baseline,LOADER,DIAGNOSTIC

DATA=OUT.parents[1]/'audit-play/hdr-output/roomnew'
RES=ROOT/'resources/gui-resources'
EVENTS=[];WARN=[]


def messages(kind,context,s):
    if s.startswith('X2V_HDR_PANEL '):
        EVENTS.append(json.loads(s.partition(' ')[2]))
        if '--verbose' in sys.argv: print(EVENTS[-1],flush=True)
    elif 'Qt Quick' not in s or 'unknown' in s:
        print(s,flush=True)
        WARN.append(s)


class LutStore(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.ImageType.Image)

    def requestImage(self,identifier,size,requested):
        image=QImage(28,28,QImage.Format_RGB32)
        image.fill(Qt.GlobalColor.white)
        size.setWidth(28);size.setHeight(28)
        return image


def entry_harness(s):
    # Use the literal candidate loader and action dispatch, supplying only
    # the stock root / state model that cannot be instantiated on macOS.
    delta=changes(baseline())
    assert LOADER in delta['X2VMainContent.qml'].decode()
    assert DIAGNOSTIC in delta['main.qml'].decode()
    extra=LOADER.replace('HblmTypes.E_ScreenStatus_Fading','5').replace('HblmTypes.E_ScreenStatus_Off','6')
    return s[:s.index('    Loader {\n        id: wrapper')]+'''
    property bool lastAccepted: false
    property int entries: 0
    function dispatch(cmd) {
        lastAccepted=false;
        if (false) {}'''+DIAGNOSTIC+'''
        return lastAccepted;
    }
    QtObject { id: mainContentLoader; property var item:root }
    QtObject { id: media_browse_loader; property var item:browser; property bool visible:browser.visible }
    QtObject {
        id:mainViewModel
        property bool screenEVF:win.evf
        property bool showWindow:true
        property QtObject liveview:QtObject { property int screenStatus:1 }
        signal toggle_screen(string name,var args)
        onToggle_screen:(name,args)=> { if(name==="browse_view"){++win.entries;win.live=false;} }
    }
    Item {
        id: root
        anchors.fill: parent
        state:win.live?"liveview":"browse_view"
        states:[State{name:"liveview"},State{name:"browse_view"}]
        function stockState(){return state}
        function uiLog(n,d){ if(n==="hdr_action")win.lastAccepted=d.ok; }
        Binding { target:root; property:"x2vPhotoAvailable";value:!win.video&&win.photo&&win.observerOn }
    '''+extra+''' }
}'''


def prepare(tmp,fixture,actions=False):
    pkg=tmp/'com/hasselblad/constants'
    pkg.mkdir(parents=True)
    (pkg/'qmldir').write_text('module com.hasselblad.constants\nsingleton Constants 1.0 Constants.qml\n')
    (pkg/'Constants.qml').write_text('''pragma Singleton
import QtQuick
QtObject {
    property bool hdrRendering: false
    property real panelHeadRoom: 0
    property string hdrFullsizeLut: "image://lutstore/LUT/3-1"
    property string imageFragmentShaderFilename: "qrc:/shaders/photo.frag.qsb"
    property string photoVertexShaderFilename: "qrc:/shaders/photo.vert.qsb"
    property string photoFragmentShaderFilename: "qrc:/shaders/photo_oes_target.frag.qsb"
    property bool failure: false
}''')
    for name in COMPONENTS:
        text=(HERE/name).read_text()
        if name=='PanelProbe.qml':
            text=text.replace('file:///tmp/x2v-hdr-probe/',(tmp/'material').as_uri()+'/')
        if fixture and name=='PanelFrame.qml':
            # The software renderer has no fragment program. Supply only
            # status for the lifecycle cases; the GPU checks are separate.
            text=text.replace('effect.status','(Constants.failure ? ShaderEffect.Error : ShaderEffect.Compiled)')
        (tmp/name).write_text(text)
    harness=(HERE/'Harness.qml').read_text()
    (tmp/'Harness.qml').write_text(entry_harness(harness) if actions else harness)
    table='qt/qml/app/qml/components/HblImageShader.qml'
    records=[(table,RES/'3'/table)]
    for k in ('photo.vert.qsb','photo.frag.qsb','photo_oes_target.frag.qsb'):
        records.append(('shaders/'+k,RES/'0/shaders'/k))
    spec=tmp/'local.qrc'
    spec.write_text('<RCC><qresource prefix="/">'+''.join(
        '<file alias="'+k+'">'+str(p)+'</file>' for k,p in records)+'</qresource></RCC>')
    compiler=next((ROOT/'.venv/lib').glob('python*/site-packages/PySide6/Qt/libexec/rcc'))
    rcc=tmp/'local.rcc'
    subprocess.run([compiler,'--binary','-o',rcc,spec],check=True,env=dict(os.environ,TMPDIR=str(tmp)))
    assert QResource.registerResource(str(rcc))
    mat=tmp/'material';mat.mkdir()
    for p in DATA.glob('*.ppm'):
        shutil.copyfile(p,mat/p.name)
    return mat


def wait(pred,ms=1200):
    end=time.monotonic()+ms/1000
    while not pred() and time.monotonic()<end:
        QTest.qWait(8)
    assert pred(),EVENTS[-2:]


def actions(tmp):
    mat=prepare(tmp,True,True)
    shutil.copyfile(DATA/'ready.json',mat/'ready.json')
    engine=QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',LutStore())
    engine.load(QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert len(engine.rootObjects())==1
    win=engine.rootObjects()[0]
    find=lambda:win.findChild(QObject,'x2vHdrProbe')
    ready=lambda:find() is not None and find().property('available')
    panels=lambda:win.findChild(QQuickWindow,'fullWindow').contentItem().findChildren(QObject,'x2vHdrProbeFrame')
    win.setProperty('live',True)
    assert not win.dispatch('hdrOnce1')
    win.setProperty('video',True)
    assert not win.dispatch('hdrAlbum2')
    win.setProperty('video',False)
    win.setProperty('evf',True)
    assert not win.dispatch('hdrAlbum3')
    win.setProperty('evf',False)
    assert win.dispatch('hdrAlbum4')
    assert win.property('entries')==1 and not win.property('live')
    wait(ready)
    assert not win.dispatch('hdrAlbum5') and not win.dispatch('hdrOnce')
    assert win.dispatch('hdrStatus6') and win.dispatch('hdrRefresh7')
    wait(ready)
    assert win.dispatch('hdrOnce8')
    wait(lambda:any(r['event']=='swap' for r in EVENTS))
    assert not win.dispatch('hdrRefresh9')
    assert not win.dispatch('hdrOnce10')
    assert win.dispatch('hdrBack11')
    wait(lambda:ready() and not panels())
    assert win.dispatch('hdrOnce12')
    wait(lambda:any(r['event']=='close-timeout' for r in EVENTS),11500)
    wait(lambda:ready() and not panels())
    assert win.dispatch('hdrOnce13')
    win.setProperty('evf',True)
    wait(lambda:find() is None and not panels())
    assert not win.dispatch('hdrOnce14')
    win.setProperty('evf',False)
    wait(ready)
    assert win.dispatch('hdrOnce15')
    win.setProperty('live',True)
    wait(lambda:find() is None and not panels())
    report=dict(scope='B5 source delta under Qt software. Camera models and shader status simulated; real published files, loader, command dispatch and timers.',
                checks=['photo-entry','block-video','block-evf','block-duplicate','refresh','status',
                        'manual-exit','10-second-expiry','evf-unload','photo-page-exit'],
                events=EVENTS)
    (OUT/'diagnostic-actions.json').write_text(json.dumps(report,indent=2)+'\n')
    print('actions',len(EVENTS),'events')
    win.close()
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)


def check(tmp,fixture):
    mat=prepare(tmp,fixture)
    shutil.copyfile(DATA/'ready.json',mat/'ready.json')
    engine=QQmlApplicationEngine()
    engine.addImportPath(str(tmp))
    engine.addImageProvider('lutstore',LutStore())
    engine.load(QUrl.fromLocalFile(str(tmp/'Harness.qml')))
    assert len(engine.rootObjects())==1
    win=engine.rootObjects()[0]
    assert isinstance(win,QQuickWindow)
    find=lambda:win.findChild(QObject,'x2vHdrProbe')
    wait(lambda:find() is not None)
    probe=find()
    button=probe.findChild(QObject,'x2vHdrPreviewButton')
    wait(lambda:button.isVisible())
    owner=win.findChild(QQuickWindow,'fullWindow')
    assert owner is not None and owner is not win
    flag=lambda name:bool(find().property(name))
    panels=lambda:owner.contentItem().findChildren(QObject,'x2vHdrProbeFrame')
    def released():
        wait(lambda:not panels() and (not find() or not flag('opened')))
    def shown():
        wait(lambda:flag('available'))
        start=len(EVENTS)
        assert win.open()
        assert not win.open()
        wait(lambda:any(e['event']=='swap' for e in EVENTS[start:]),2700)
        event=next(e for e in EVENTS[start:] if e['event']=='swap')
        assert event['permitted'] and event['sameWindow'] and event['lutMatches']
        assert len(panels())==1
        return event
    checks=[]
    if not fixture:
        assert win.open()
        wait(lambda:any(e['event']=='close-not-presented' for e in EVENTS),3100)
        assert not any(e['event']=='swap' for e in EVENTS)
        released()
        checks.append('uncompiled-fail-closed')
    else:
        shots=DATA.parent/'afternoon'
        for i in range(1,10):
            marker=shots/('ready-%s.json'%i)
            pair=json.loads(marker.read_text())
            for k in ('base','gain'):
                shutil.copyfile(shots/pair[k],mat/pair[k])
            shutil.copyfile(marker,mat/'ready.json')
            probe.reset('refresh')
            event=shown()
            assert event['serial']==i and event['frameIndex']==pair['frameIndex']
            win.back()
            released()
        checks.append('nine-distinct-native-frames')
        for key,value in [('evf',True),('zoom',True),('held',True),('grid',True),
                          ('moving',True),('video',True),('hdrRequested',False),
                          ('playVisible',False),('photo',False),('live',True),
                          ('lutReady',False),('h',0.)]:
            prior=win.property(key)
            shown()
            assert win.setProperty(key,value)
            released()
            assert not win.open()
            assert not button.isVisible(),key
            assert win.setProperty(key,prior)
            wait(lambda:flag('available'))
            checks.append('exit-'+key)
        for k,v in [('alternate',True),('h',1.75)]:
            shown()
            assert win.setProperty(k,v)
            released()
            checks.append('exit-'+k+'-changed')
        wait(lambda:flag('available'))
        start=len(EVENTS)
        assert win.open()
        assert win.setProperty('zoom',True)
        released()
        QTest.qWait(50)
        assert not any(e['event']=='swap' for e in EVENTS[start:])
        win.setProperty('zoom',False)
        checks.append('retire-inflight')
        for k,v in [('gain','file:///bad.ppm'),('base','base-8.ppm'),('width',486),
                    ('hdrReady',False),('basePrimaries','709'),('capacityMax',0)]:
            record=dict(pair)
            record[k]=v
            (mat/'ready.json').write_text(json.dumps(record))
            start=len(EVENTS)
            probe.reset('refresh')
            wait(lambda:any(e['event']=='no-pair' for e in EVENTS[start:]))
            assert not win.open() and not panels() and not button.isVisible()
            checks.append('reject-'+k)
        (mat/'ready.json').unlink()
        start=len(EVENTS)
        probe.reset('refresh')
        wait(lambda:any(e['event']=='no-pair' for e in EVENTS[start:]))
        assert not win.open() and not panels()
        checks.append('no-file')
        shutil.copyfile(marker,mat/'ready.json')
        probe.reset('refresh')
        wait(lambda:flag('available'))
        output=mat/pair['gain']
        output.write_bytes(b'P6\n1 1\n255\n\x00\x00\x00')
        assert win.open()
        released()
        assert EVENTS[-2]['event']=='close-texture-or-shader-error'
        checks.append('reject-gain-size')
        shutil.copyfile(shots/pair['gain'],output)
        shown()
        win.setProperty('shaderError',True)
        released()
        win.setProperty('shaderError',False)
        checks.append('exit-shader-error')
        shown()
        win.setProperty('observerOn',False)
        released()
        assert not find()
        checks.append('exit-unload')
    report=dict(scope='Offscreen software Qt, simulated camera model and LUT provider; real PPM input and OEM HblImageShader QML, no physical display or HDR proof.',
                simulated_shader_status=fixture,checks=checks,events=EVENTS)
    (OUT/('lifecycle-fixture.json' if fixture else 'lifecycle-software.json')).write_text(
        json.dumps(report,indent=2)+'\n')
    print(len(checks),'checks',len(EVENTS),'events')
    QTest.qWait(50)
    win.close()
    engine.deleteLater()
    QCoreApplication.sendPostedEvents(None,QEvent.DeferredDelete)


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    app=QGuiApplication([])
    qInstallMessageHandler(messages)
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        if '--actions' in sys.argv:actions(Path(d))
        else:check(Path(d),'--fixture' in sys.argv)
