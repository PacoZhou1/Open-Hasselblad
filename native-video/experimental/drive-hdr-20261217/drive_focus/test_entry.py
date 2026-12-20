"""Exercise the stock tap target, not just the grid after a successful open."""
from pathlib import Path
import sys
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from test_drive import (setup, R, W, CACHE, Adapter, SvgProvider, QQuickWidget, Qt,
                        QTest, QPoint, QApplication, QUrl, json, tempfile, content)


def run(tmp, original, start_video=True):
    dest = setup(tmp)
    if original.is_dir():
        body = content(original)['DriveAttach.qml'].decode()
    else:
        body = original.read_text()
    (dest/'DriveAttach.qml').write_text(body)
    src = (HERE/'Probe.qml').read_text().replace('STOCK', (CACHE/'stock').as_uri())
    if not start_video:
        src = src.replace('bool startVideo: true', 'bool startVideo: false')
    if 'property var stillDrive' in body:
        src = src.replace('id:drive;', 'id:drive;stillDrive:photo;')
    (tmp/'Probe.qml').write_text(src)
    view = QQuickWidget()
    view.setFixedSize(1024,768)
    view.setResizeMode(QQuickWidget.SizeRootObjectToView)
    view.engine().addImportPath(str(tmp/'imports'))
    receipt = json.loads((CACHE/'provenance.json').read_text())
    adapter = Adapter(receipt)
    view.rootContext().setContextProperty('sim',adapter)
    view.engine().addImageProvider('svg',SvgProvider(receipt['assets']))
    view.setSource(QUrl.fromLocalFile(str(tmp/'Probe.qml')))
    view.show()
    delay = QTest.qWait
    delay(90)
    assert view.status() == QQuickWidget.Ready, [e.toString() for e in view.errors()]
    r = view.rootObject()
    attach = r.property('attach')
    def box():
        c = attach.property('driveControl')
        return None if c is None else [round(c.width(),2), round(c.height(),2), c.isEnabled(), c.isVisible()]
    def click(x=305, expected=1, neighbor=0):
        delay(365)
        before=r.property('clicks'),r.property('meterClicks')
        pos=QPoint(x,707)
        QTest.mousePress(view, Qt.LeftButton, Qt.NoModifier, pos)
        delay(37)
        assert attach.property('driveControl').property('pressed')==bool(expected),(x,box())
        QTest.mouseRelease(view, Qt.LeftButton, Qt.NoModifier, pos)
        delay(36)
        assert r.property('clicks')-before[0]==expected,(x,box(),expected)
        assert r.property('meterClicks')-before[1]==neighbor
    def geometry():
        w,h,enabled,visible=box()
        assert w>=120 and h>=120 and enabled and visible,box()
        assert str(attach.property('driveControl').property('symbol').toString())==r.property('icon')
    geometry()
    click()
    print('first',start_video,box())
    r.setProperty('startVideo',False);delay(55);click()
    for attr in ('activeButton','useStock'):
        r.setProperty('startVideo',True);delay(33)
        r.setProperty(attr,False);delay(40)
        r.setProperty(attr,True);delay(52)
        geometry();click()
        r.setProperty('startVideo',False);delay(50);click()
    r.setProperty('timerMode',True);delay(73);click()
    assert box()[0] > 219, box()
    click(443)
    r.setProperty('timerMode',False);delay(65)
    if 'property var stillDrive' in body:
        r.setProperty('six',True);delay(56);geometry();click()
        r.setProperty('six',False);delay(37)
    geometry()
    click(183,expected=0,neighbor=1)
    r.setProperty('allowed',False);delay(59)
    click(expected=0)
    r.setProperty('allowed',True);delay(55)
    click()
    print('PASS',r.property('clicks'),'stock clicks, neighbor and blocked control',flush=True)
    view.setSource(QUrl())


if __name__=='__main__':
    app=QApplication([])
    for boot in (True,False):
        with tempfile.TemporaryDirectory(dir=W) as tmp:
            run(Path(tmp), Path(sys.argv[1]), boot)
