"""Run the shipping progress component with synthetic supervisor messages."""
from ui_stage import WORK,HERE
import os
os.environ['QT_QPA_PLATFORM']='offscreen'
os.environ['QT_QUICK_BACKEND']='software'
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QUrl,QPoint,Qt,qInstallMessageHandler
from PySide6.QtQuickWidgets import QQuickWidget
from PySide6.QtTest import QTest
page='''import QtQuick
Rectangle {
    id: root; width: 1024; height: 768; color: "#333"
    Image {source:"photo.png"; anchors.fill: parent}
    property bool isUsbQuestion: false
    property int requests:0
    QtObject {id: recorder; property bool videoMode:false}
    QtObject {id: modeTransition; property bool active:false}
    QtObject {id: videoGallery; property bool visible:false}
    QtObject {id: experimentalUiLoader; property var item:null}
    QtObject {id: rec;property bool fresh:true;property string mode:"photo";property string session:"down";property bool busy:false;property bool usbHold:false}
    function writeCmd(cmd){requests++; return "x"}
    function activate() {reviewSix({six_available:true,photo_ready:true,job_kind:"",boot_pending:0});askSix();askSix()}
    function stageJob() {reviewSix({job_kind:"six",six_ticket:"x",six_stage:"merge"})}
    function oldJob() {reviewSix({job_kind:"",six_ticket:"w",six_stage:"done",six_rc:31})}
    function finishJob() {reviewSix({job_kind:"",six_ticket:"x",six_stage:"done",six_rc:31})}
''' + (HERE/'six-ui.inc.qml').read_text() + '\n}\n'
out=WORK/'preview'
(out/'mock.qml').write_text(page)
messages=[]
qInstallMessageHandler(lambda _,__,msg:messages.append(msg))
app=QApplication([])
import sys
sys.path.insert(0,str(HERE.parents[1]/'simulator'))
from simulator import load_fonts
load_fonts(app)
view=QQuickWidget()
view.setSource(QUrl.fromLocalFile(str(out/'mock.qml')))
view.show()
QTest.qWait(90)
assert view.status()==QQuickWidget.Ready, messages
root=view.rootObject()
root.activate()
assert root.property('requests')==1
root.stageJob()
QTest.qWait(240)
view.grabFramebuffer().save(str(out/'merging.png'))
root.oldJob()
assert root.property('sixWaiting')
root.finishJob()
QTest.qWait(100)
assert not root.property('sixWaiting') and '6 张 RAW' in root.property('sixTip')
view.grabFramebuffer().save(str(out/'refused.png'))
QTest.mouseClick(view,Qt.LeftButton,Qt.NoModifier,QPoint(512,339))
assert not root.property('sixTip')
print('PASS',messages[-6:])
assert not messages
view.setSource(QUrl())
