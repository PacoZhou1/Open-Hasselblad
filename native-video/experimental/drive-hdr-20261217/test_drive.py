"""D2 camera GUI delegates and stock grid under Qt offscreen. No physical camera."""
from pathlib import Path
import tempfile,shutil,os,tarfile,json,sys,hashlib
from drive_six import HERE,one,grid,attach
os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1')
R=HERE.parents[2]
W=R/'local-verification/drive-hdr-20261217'
SIM=R/'native-video/simulator'
CACHE=SIM/'cache'
FIX=R/'local-verification/ui-refinements-20261111'
sys.path.insert(0,str(SIM))
from simulator import SvgProvider,Simulator,load_fonts
from PySide6.QtCore import Qt,QUrl,Slot,QTranslator,qInstallMessageHandler,QObject,QPoint
from PySide6.QtGui import QImage,QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtSvg import QSvgRenderer

class Adapter(Simulator):
    @Slot(QUrl,result='QVariantMap')
    def svgSize(self,url):
        if url.isLocalFile() and url.path().endswith('.png'):
            size=QImage(url.toLocalFile()).size()
            return dict(width=size.width(),height=size.height())
        return super().svgSize(url)

def content(rel):
    m=json.loads((rel/'manifest.json').read_text())
    b=rel/m['package']
    assert m['sha256']==hashlib.sha256(b.read_bytes()).hexdigest()
    with tarfile.open(b)as arc:
        return {Path(x.name).name:arc.extractfile(x).read() for x in arc if x.isfile()}

def glyph():
    # Rasterize a new UI symbol from its vector source for the stock image loader.
    svg=QSvgRenderer(str(HERE/'x2v_drive_six.svg'))
    assert svg.isValid()
    tmp=QImage(332,332,QImage.Format_ARGB32_Premultiplied)
    tmp.fill(Qt.transparent)
    g=QPainter(tmp)
    svg.render(g)
    g.end()
    return tmp.scaled(83,83,Qt.KeepAspectRatio,Qt.SmoothTransformation)

def setup(tmp,rel=None):
    src=content(rel or R/'releases/x2v-20261216d2-field')
    dest=tmp/'candidate'
    dest.mkdir()
    (dest/'assets').mkdir()
    if not rel:
        src['VideoDriveGrid.qml']=grid(src['VideoDriveGrid.qml'].decode()).encode()
        src['DriveAttach.qml']=attach(src['DriveAttach.qml'].decode()).encode()
        src['SixDrive.qml']=(HERE/'SixDrive.qml').read_bytes()
        assert glyph().save(str(dest/'assets/x2v_drive_six.png'))
    else:
        (dest/'assets/x2v_drive_six.png').write_bytes(src['x2v_drive_six.png'])
    for icon in ('x2v_drive_video.png','x2v_experimental.png'):
        (dest/'assets'/icon).write_bytes(src[icon])
    for name in [n for n in src if n.endswith('.js')]+['ExposureTouchTabs.qml','VideoDriveGrid.qml','DriveAttach.qml','SixDrive.qml','ExperimentalMenuEntry.qml']:
        (dest/name).write_text(src[name].decode().replace('qrc:/qt/qml/app/qml/',(CACHE/'stock').as_uri()+'/'))
    shutil.copytree(CACHE/'imports',tmp/'imports')
    const=tmp/'imports/com/hasselblad/constants/Constants.qml'
    if 'property var popupBackgroundColor:' not in const.read_text():
        const.write_text(const.read_text().replace('QtObject {','QtObject {\nproperty var popupBackgroundColor:"#181818"'))
    src=(FIX/'Review.qml').read_text().replace('STOCK',(CACHE/'stock').as_uri()).replace('FRAME',(SIM/'media/frame-0.jpg').as_uri())
    src=one(src,'id:driveAttach;stockRoot:root;recorder:recorder','id:driveAttach;stockRoot:root;recorder:recorder;stillDrive:selector')
    src=one(src,'    Component.onCompleted: driveAttach.scan()', '''    property var selectorModel:selector
    property var cameraModel:fakeCamera
    property int groups:0
    property bool savedSelection:false
    property int afStarts:0
    property int afStops:0
    function save(enable) { savedSelection=enable }
    function doFindFocusExtended(flags) { ++afStarts }
    function doStop_session() { ++afStops }
    QtObject {
        id:fakeCamera
        property int forward_input_events:0
        property int drive_mode:0
        property int focus_mode:4
        property bool find_focus_active:false
        property bool find_focus_extended_active:false
        property bool stop_session_active:false
        property bool do_exposure_active:false
        property int exposures_processing_counter:0
    }
    Candidate.SixDrive {
        id: selector
        available:true; prefs:root; camera:fakeCamera; focusView:root
        guardAllowed:true; awake:true; photoReady:true
        onScreen:root.reviewPage==="live"
        video:recorder.videoMode; photo:!recorder.videoMode
        onRequestPhoto:recorder.setVideoMode(false)
        onRequestExposure: { ++root.groups; captureBusy=true }
    }
    Component.onCompleted: { driveAttach.scan();selector.readSelection(false); }''')
    src=src.replace('property bool videoMode:true','property bool videoMode:false')
    src=one(src,'function close(){wasClosed=true;}', 'function close(){wasClosed=true;root.reviewPage="live";}')
    src=src[:src.index('    Item {\n        id:mainMenuOwner')]+'}\n'
    (tmp/'Review.qml').write_text(src)
    return dest

def run(tmp,rel=None):
    dest=setup(tmp,rel)
    view=QQuickWidget()
    view.setFixedSize(1024,768)
    view.setResizeMode(QQuickWidget.SizeRootObjectToView)
    view.engine().addImportPath(str(tmp/'imports'))
    receipt=json.loads((CACHE/'provenance.json').read_text())
    adapter=Adapter(receipt)
    view.rootContext().setContextProperty('sim',adapter)
    view.engine().addImageProvider('svg',SvgProvider(receipt['assets']))
    view.setSource(QUrl.fromLocalFile(str(tmp/'Review.qml')))
    view.show()
    delay=QTest.qWait
    delay(100)
    assert view.status()==QQuickWidget.Ready,[e.toString() for e in view.errors()]
    r=view.rootObject()
    r.setProperty('reviewPage','drive');delay(50)
    g=r.property('grid');s=r.property('selectorModel');cam=r.property('cameraModel')
    assert g.property('count')==8 and g.property('attached')
    slot=r.find(r,'x2vSelectSix')
    assert slot and slot.isVisible()
    def choose():
        pos=slot.mapToScene(slot.boundingRect().center()).toPoint()
        QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,pos);delay(100)
    choose()
    print('selected',s.property('selected'),s.property('ready'),r.property('reviewPage'),r.property('lastNativeMode'),flush=True)
    assert s.property('ready') and r.property('groups')==0 and r.property('lastNativeMode')==-1
    r.setProperty('reviewPage','drive');delay(72)
    assert g.property('currentIndex')==7 and r.property('savedSelection')
    assert view.grabFramebuffer().save(str(W/'drive.png'))
    g.setProperty('currentIndex',4)
    delay(22)
    assert g.property('currentIndex')==4 and s.property('selected'), 'highlight must not snap back or choose'
    assert r.property('lastNativeMode')==-1
    r.setProperty('reviewPage','live');delay(30)
    r.setProperty('reviewPage','drive');delay(30)
    assert g.property('currentIndex')==7
    assert not s.press(False,False,False) or not r.property('groups')
    s.press(False,True,False)
    choose()
    for group in (1,2):
        assert s.press(True,False,False)
        assert s.press(False,False,False)
        for _ in range(3):s.press(False,False,True)
        delay(90)
        assert r.property('groups')==group and s.property('locked')
        assert not g.select(6,False)
        s.press(False,True,False);s.press(True,True,False)
        s.setProperty('captureBusy',False)
        assert s.property('ready')
    assert r.property('afStarts')==2 and r.property('afStops')==2
    r.setProperty('reviewPage','drive');delay(20)
    assert g.select(0,True) and not s.property('selected')
    assert not r.property('savedSelection') and r.property('lastNativeMode')==10
    assert not s.press(False,False,False) and cam.property('forward_input_events')==0
    assert r.property('groups')==2
    for i,mode in enumerate([10,20,30,40,50,60]):
        r.setProperty('reviewPage','drive');delay(5)
        assert g.select(i,False) and r.property('lastNativeMode')==mode
    assert g.select(6,True) and r.property('recording').property('videoMode')
    delay(40)
    r.setProperty('reviewPage','drive');delay(50)
    choose()
    assert s.property('ready') and not r.property('recording').property('videoMode')
    # Hold full in photo, change USB/menu or lose focus before dispatch.
    for attr,hold in [('busy',True),('awake',False),('photoReady',False),('available',False)]:
        cam.setProperty('exposures_processing_counter',1)
        assert s.press(False,False,False)
        delay(45)
        s.setProperty(attr,hold); delay(76)
        assert not s.property('committing'),attr
        s.press(False,True,False)
        cam.setProperty('exposures_processing_counter',0)
        s.setProperty(attr,not hold);delay(65)
        assert not s.property('captureBusy') and r.property('groups')==2
    assert s.press(True,False,False)
    r.setProperty('reviewPage','drive');delay(56)
    r.setProperty('reviewPage','live');delay(20)
    s.press(False,False,False)
    delay(70); s.press(False,True,False);s.press(True,True,False)
    assert r.property('groups')==2
    cam.setProperty('focus_mode',8)
    af=r.property('afStarts')
    for i in range(3):
        s.press(True,False,False);s.press(False,False,False)
    delay(95)
    assert r.property('groups')==3 and r.property('afStarts')==af
    s.press(False,True,False);s.press(True,True,False);s.setProperty('captureBusy',False)
    cam.setProperty('drive_mode',0);delay(35)
    assert not s.property('selected') and not r.property('savedSelection')
    assert cam.property('forward_input_events')==0
    view.setSource(QUrl())
    print('PASS 8 selectors, photo and video routes, repeat guards and multi-group release.')

if __name__=='__main__':
    app=QApplication([])
    load_fonts(app)
    zh=QTranslator()
    zh.load(str(R/'resources/gui-resources/5/translations/camera_zh_CN.qm'))
    app.installTranslator(zh)
    W.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=W)as tmp:
        run(Path(tmp),Path(sys.argv[1]) if len(sys.argv)>1 else None)
