from ui_stage import *
import tempfile
def render():
    d=WORK/'preview'
    d.mkdir(exist_ok=True)
    with tarfile.open(P/M['package'])as a:
        q=next(x for x in a if x.name.endswith('/ExperimentalVideoSettings.qml'))
        text=settings(a.extractfile(q).read().decode())
    (d/'ExperimentalVideoSettings.qml').write_text(text)
    script=(ROOT/'local-verification/remaining-20261214/usb/render-menu.py').read_text()
    start=script.index('HERE = Path(')
    script=script[:start]+'HERE=Path('+repr(str(d))+')\n'+script[script.index('ROOT = Path('):]
    script=one(script,"SOURCE=HERE/'ui'","SOURCE=HERE")
    script=one(script,'videoIbisEnabled: true','videoIbisEnabled: true; sixAvailable: true; sixPhoto: true; onSixRequested: rootHost.fired++')
    script=one(script,'width: 1024; height: 768','id: rootHost; property int fired: 0; width: 1024; height: 768')
    script=script[:script.index("QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(875, y))")]+'''
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(875, y))
QTest.qWait(130)
assert menu.property("autoPhocus")
view.grabFramebuffer().save(str(HERE / "photo.png"))
QTest.mouseClick(view, Qt.LeftButton, Qt.NoModifier, QPoint(774, y+94))
QTest.qWait(350)
assert menu.property("sixConfirm")
view.grabFramebuffer().save(str(HERE / "confirm.png"))
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(211,682))
QTest.qWait(50)
assert not menu.property("sixConfirm") and root.property("fired")==0
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(720,y+94))
QTest.qWait(60)
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(751,682))
QTest.qWait(50)
assert root.property("fired")==1 and not menu.property("sixConfirm")
menu.setProperty("sixPhoto",False)
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(720,y+94))
assert not menu.property("sixConfirm")
print("PASS",messages[-3:])
view.setSource(QUrl())
'''
    exec(compile(script,'sim-6','exec'),{})
if __name__=='__main__':render()
