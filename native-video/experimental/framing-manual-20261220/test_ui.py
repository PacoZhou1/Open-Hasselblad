"""Exercise the packaged menu, persistent settings, stock controls and display only."""
import os
os.environ.update(QT_QPA_PLATFORM='offscreen', QT_QUICK_BACKEND='software',
                  QML_XHR_ALLOW_FILE_READ='1',QML_XHR_ALLOW_FILE_WRITE='1',
                  QML_DISABLE_DISK_CACHE='1')
from pathlib import Path
import json
import shutil
import sys
import tarfile
import tempfile

from PySide6.QtCore import QObject, QUrl, QPoint, Qt, Slot, qInstallMessageHandler
from PySide6.QtGui import QImage
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtWidgets import QApplication
from PySide6.QtTest import QTest
from PySide6.QtSvg import QSvgRenderer
from build import ROOT, WORK, OUT

SIM = ROOT/'native-video/simulator'
sys.path.insert(0, str(SIM))
from simulator import SvgProvider, load_fonts

assets = json.loads((SIM/'cache/provenance.json').read_text())['assets']


class DesktopSvgSize(QObject):
    @Slot(QUrl, result='QVariantMap')
    def svgSize(self, source):
        file = Path(assets)/'icons'/(Path(source.path()).stem+'.svg')
        size = QSvgRenderer(str(file)).defaultSize()
        return dict(width=size.width(), height=size.height())


def scene(d):
    stock = d/'stock'
    shutil.copytree(SIM/'cache/stock', stock)
    directory = stock/'components/qmldir'
    if 'GenericConfirm 1.0' not in directory.read_text():
        with directory.open('a') as f:
            f.write('\nGenericConfirm 1.0 GenericConfirm.qml\n')
    manifest = json.loads((OUT/'manifest.json').read_text())
    conf = d/'video-framing.conf'
    with tarfile.open(OUT/manifest['package']) as archive:
        for f in archive:
            if not f.name.endswith(('.qml','.js')): continue
            data = archive.extractfile(f).read().decode()
            text = data.replace('qrc:/qt/qml/app/qml/', stock.as_uri()+'/')
            text = text.replace('file:///blackbox/x2v-native-20261011/product/video-framing.conf',conf.as_uri())
            (d/Path(f.name).name).write_text(text)
    main = (d/'main.qml').read_text()
    guide = main[main.index('    VideoFrameGuide {'):main.index('    Loader {\n        id: liveviewLoader')]
    lake = ROOT/'local-verification/recovery-20261216/afternoon/X2V_PRR_20261216_134915.ppm'
    art = ('Image {anchors.fill:parent; z:-1; source: "'+lake.as_uri()+'"}' if lake.exists()
           else 'Rectangle {anchors.fill:parent; z:-1; color:"#93add6"}')
    src = (Path(__file__).parent/'test_view.inc').read_text()
    (d/'Demo.qml').write_text(src.replace('// GUIDE',guide).replace('// ART',art))
    return conf


def test(d):
    pref_file = scene(d)
    view = QQuickWidget()
    view.resize(1024,768)
    view.setResizeMode(QQuickWidget.SizeRootObjectToView)
    view.engine().addImportPath(str(SIM/'cache/imports'))
    provider = SvgProvider(assets)
    view.engine().addImageProvider('svg',provider)
    helper = DesktopSvgSize()
    view.rootContext().setContextProperty('sim',helper)
    view.show()

    def open_ui():
        view.setSource(QUrl())
        view.setSource(QUrl.fromLocalFile(str(d/'Demo.qml')))
        QTest.qWait(130)
        assert view.status() == QQuickWidget.Ready, [e.toString() for e in view.errors()]
        root = view.rootObject()
        assert root.setProperty('menus', True)
        QTest.qWait(40)
        def find(name):
            obj = root.findChild(QObject,name)
            assert obj is not None,name
            return obj
        return (root,find('x2vVideoPreferences'),find('x2vExperimentalVideoSettings'),
                find('x2vExperimentalSettingsScroll'),find('x2vVideoFrameGuide'))

    root,prefs,menu,scroll,matte = open_ui()
    def click(x,y):
        QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(round(x),round(y)))
        QTest.qWait(80)
    def grab(name=None):
        QTest.qWait(80)
        shot = view.grabFramebuffer()
        if name: assert shot.save(str(WORK/(name+'.png')))
        return shot

    def tap_row(row):
        y = scroll.property('y')+row*94+47-scroll.property('contentY')
        assert scroll.property('y') < y < 768
        click(835,y)
    def reveal():
        scroll.setProperty('contentY',3*94)
        QTest.qWait(40)
    assert prefs.property('ready') and not prefs.property('manualOnEntry')
    assert prefs.property('guideIndex') == 0
    reveal()
    grab('default')
    tap_row(6)
    assert prefs.property('manualOnEntry') and prefs.property('guideIndex') == 0
    # Changing only the exposure preference never opts the user into a mask.
    assert pref_file.read_text().strip() == 'v1 open 1'
    root,prefs,menu,scroll,matte = open_ui()
    root.setProperty('menus',False)
    assert prefs.property('manualOnEntry') and prefs.property('guideIndex') == 0
    assert matte.property('band') == 0 and not matte.property('visible')
    root.setProperty('menus',True)
    reveal()
    for i,(name,size) in enumerate([('open',0),('16x9',96),('2x1',128),('21x9',165)]):
        tap_row(5)
        assert menu.property('page') == 'guide'
        if i == 2: grab('ratios')
        click(260,scroll.property('y') + 130*i + 65)
        assert menu.property('page') == '' and prefs.property('guideIndex') == i
        assert not prefs.property('failed')
        if i==1: grab('menu')
        assert not matte.property('visible')
        root.setProperty('menus',False)
        assert matte.property('visible') == bool(i)
        assert matte.property('band') == size
        root.setProperty('hideTabs',True)
        image = grab(name)
        if i == 0: base = image
        else:
            h = image.height()
            scale = h//768
            mid = image.width()//2
            for y in [size,h//scale-size-1]:
                assert image.pixel(mid,y*scale)==base.pixel(mid,y*scale)
            for y in [size-1,h//scale-size]:
                assert image.pixelColor(mid,y*scale).lightness() < base.pixelColor(mid,y*scale).lightness()
        root.setProperty('hideTabs',False)
        if i==1:
            root.setProperty('filming',True)
            live = grab('recording')
            # Last row of the selected 16:9 content, with the stock control bar.
            for x in [100,340,584,841]:
                scale = live.height()//768
                assert live.pixel(x*scale,671*scale)==base.pixel(x*scale,671*scale)
            assert matte.property('visible')
            root.setProperty('filming',False)
        root.setProperty('menus',True)

    for row,prop in [(7,'histogramEnabled'),(8,'videoIbisEnabled'),(9,'gyroExportEnabled')]:
        value = menu.property(prop)
        tap_row(row)
        assert menu.property(prop) != value, prop
    scroll.setProperty('contentY',scroll.property('contentHeight')-scroll.property('height'))
    tap_row(10)
    assert menu.property('autoPhocus')
    tap_row(11)
    assert menu.property('sixConfirm')
    menu.setProperty('sixConfirm',False)
    reveal()
    root.setProperty('filming',True)
    tap_row(6);tap_row(5)
    assert prefs.property('manualOnEntry') and not menu.property('page')
    root.setProperty('filming',False)
    root,prefs,menu,scroll,matte = open_ui()
    assert prefs.property('manualOnEntry') and prefs.property('guideIndex') == 3
    root.setProperty('menus',False)
    root.setProperty('hideTabs',True)
    for prop in ['video','magnify','focusMagnify','standby','playback','drawer','transition','usb','showControls']:
        default = root.property(prop)
        root.setProperty(prop,not default)
        assert not matte.property('visible'), prop
        root.setProperty(prop,default)
        assert matte.property('visible'), prop
    click(410,35);click(440,351);click(810,720)
    assert root.property('hits')==3
    pref_file.write_text('v1 16x9 1extra\n')
    root,prefs,menu,scroll,matte = open_ui()
    assert not prefs.property('manualOnEntry') and prefs.property('guideIndex')==0
    view.setSource(QUrl())
    print("PASS: menu, 4 render bounds, switches, six, busy, persistence, invalid preferences, scene transitions, hit testing")


if __name__=='__main__':
    app=QApplication([])
    load_fonts(app)
    with tempfile.TemporaryDirectory(dir=WORK) as temp:
        test(Path(temp))
