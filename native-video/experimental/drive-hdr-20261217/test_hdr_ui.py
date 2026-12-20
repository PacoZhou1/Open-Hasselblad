"""Render and press the user-facing controls in a real packaged test build."""
from test_drive import *
from PySide6.QtCore import QUrl
import json
def stage(root,pack):
    cache=root/'stock'
    shutil.copytree(CACHE/'stock',cache)
    f=cache/'components/qmldir'
    if 'GenericConfirm 1.0' not in f.read_text():f.write_text(f.read_text()+'GenericConfirm 1.0 GenericConfirm.qml\n')
    for name in ('Catalog.js','VideoGallery.qml','VideoPlaybackControls.qml','ExperimentalVideoSettings.qml','PlaybackSession.qml'):
        src=pack[name].decode().replace('qrc:/qt/qml/app/qml/',cache.as_uri()+'/')
        src=src.replace('import com.hasselblad.keys','')
        (root/name).write_text(src)
    items=[]
    for i,stem in enumerate(('174240','172827','151254','145619','144643','134915')):
        name='X2V_PRR_20261216_'+stem
        p=W.parent/'recovery-20261216'/'afternoon'/(name+'.ppm')
        assert p.exists()
        meta=json.loads(p.with_suffix('.json').read_text())
        items.append(dict(id=name,source=name+'.mov',title=name,thumbnail=p.as_uri(),duration=meta.get('duration',0)))
    (root/'main.qml').write_text('''import QtQuick
Item {
    id:root
    width:1024; height:768
    property bool gallery: true
    property bool armed: false
    property bool eligible: true
    property int fired: 0
    property bool started:false
    PlaybackSession {
        id:pl
        clips: '''+json.dumps(items)+'''
        available:true; fresh:true; catalogReady:true
        onCommandRequested:function(command) { if(command.op==="open") root.started=true }
    }
    VideoGallery {
        id:g
        visible:root.gallery; anchors.fill:parent
        session:pl
        hdrEnabled:root.eligible; nextHdr:root.armed
        onNextHdrRequested:function(what) {root.armed=what}
    }
    QtObject {
        id:p
        property bool busy:false
        property bool canRecord:true
        property string durationLabel:"5 分钟"
        property var selected:({id:"prr24",width:3888,height:2912,fps:24,format:"ProRes RAW",raw:true,bits:"12 bit"})
        function formats(){return [selected]}
        function fpsList(f){return [selected]}
    }
    ExperimentalVideoSettings {
        id:settings
        anchors.fill:parent
        visible:!root.gallery
        profiles:p; videoIbisEnabled:true;histogramEnabled:true;autoPhocus:true
        sixAvailable:true;sixPhoto:false
        canTryLive:root.eligible
        onTryLive:++root.fired
    }
}
''')

def run(rel):
    d=content(rel)
    with tempfile.TemporaryDirectory(dir=W) as temp:
        t=Path(temp)
        stage(t,d)
        view=QQuickWidget()
        view.setFixedSize(1024,768)
        receipt=json.loads((CACHE/'provenance.json').read_text())
        adapter=Adapter(receipt)
        view.rootContext().setContextProperty('sim',adapter)
        view.engine().addImportPath(str(CACHE/'imports'))
        view.engine().addImageProvider('svg',SvgProvider(receipt['assets']))
        view.setSource(QUrl.fromLocalFile(str(t/'main.qml')))
        view.show()
        QTest.qWait(200)
        assert view.status()==QQuickWidget.Ready, [e.toString() for e in view.errors()]
        r=view.rootObject()
        def click(w):
            QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,w.mapToScene(w.boundingRect().center()).toPoint())
            QTest.qWait(56)
        button=r.findChild(QObject,'x2vHdrNextClip')
        assert button and button.isVisible() and not r.property('armed')
        assert view.grabFramebuffer().save(str(W/'gallery.png'))
        click(button)
        assert r.property('armed') and not r.property('started')
        click(button)
        assert not r.property('armed')
        r.setProperty('eligible',False);QTest.qWait(20);assert not button.isVisible()
        r.setProperty('gallery',False)
        r.setProperty('eligible',True)
        scroll=r.findChild(QObject,'x2vExperimentalSettingsScroll')
        row=r.findChild(QObject,'x2vMonitor24')
        QTest.qWait(40)
        scroll.setProperty('contentY',scroll.property('contentHeight')-scroll.height())
        QTest.qWait(135)
        assert row.isVisible()
        assert view.grabFramebuffer().save(str(W/'monitor-menu.png'))
        click(row)
        assert r.property('fired')==1 and not r.property('started')
        r.setProperty('eligible',False)
        QTest.qWait(30)
        assert not row.isVisible()
        view.setSource(QUrl())
        print('PASS: arm, cancel, hidden while unavailable; one monitor request')
if __name__=='__main__':
    app=QApplication([])
    load_fonts(app)
    zh=QTranslator()
    zh.load(str(R/'resources/gui-resources/5/translations/camera_zh_CN.qm'))
    app.installTranslator(zh)
    run(W/sys.argv[1]/'release')
