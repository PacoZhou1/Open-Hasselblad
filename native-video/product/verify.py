"""Run the candidate's own QML/JS and session entry checks, without a camera."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile

from build import build, HERE, EDIT

os.environ["QT_QPA_PLATFORM"] = "offscreen"
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlComponent, QQmlEngine
from PySide6.QtCore import QUrl

out = build()
gui = out / "gui"
for name in EDIT:
    subprocess.run([Path(sys.executable).with_name("pyside6-qmlformat"), gui/name],stdout=subprocess.DEVNULL,check=True)
subprocess.run(["node",HERE/"verify_keys.js",gui],check=True)
arm = (out / "session.sh").read_text().split("arm_video_keys() {",1)[1].split("\n}",1)[0]
with tempfile.TemporaryDirectory() as tmp:
    # The CLI returning success is insufficient: test both the request and actual acknowledgement.
    test = r'''
LIVE=.
timeout(){ test "$*" = "3 odindb-send -s camera -p forward_input_events -- 3"; }
wait_field(){ echo "$ACK" | grep -Eqx "$2"; }
arm_video_keys() {''' + arm + "\n}\n" + '''
ACK='E_CameraKeyOption_Override(3)'
if arm_video_keys; then exit 10; fi
echo 1 >fullpress
arm_video_keys || exit 11
ACK='E_CameraKeyOption_OverrideHalfPress(2)'
if arm_video_keys; then exit 12; fi
'''
    subprocess.run(["sh","-c",test],cwd=tmp,check=True)

app = QGuiApplication([])
engine = QQmlEngine()
with tempfile.TemporaryDirectory() as tmp:
    p = Path(tmp)
    # Only the opaque vendor image and unrelated panels are stubbed.
    (p/"ExperimentalVideoUi.qml").write_bytes((gui/"ExperimentalVideoUi.qml").read_bytes())
    entry=(gui/"ExperimentalMenuEntry.qml").read_text().split('    NativeButtons.FramedImage')[0]
    (p/"ExperimentalMenuEntry.qml").write_text(entry.replace('import "qrc:/qt/qml/app/qml/components/buttons" as NativeButtons','')+'}\n')
    (p/"ExposureTouchTabs.qml").write_text('''import QtQuick
Item {property var nativeModel; property bool interactionAllowed; property string selectedParameter}''')
    (p/"ExperimentalVideoSettings.qml").write_text('''import QtQuick
Item {property var profiles;property string page;property bool gyroExportEnabled;property bool videoIbisEnabled;property bool histogramEnabled
signal gyroExportRequested(bool enabled);signal videoIbisRequested(bool enabled);signal histogramRequested(bool enabled);signal close()}''')
    component = QQmlComponent(engine)
    component.setData(b'''import QtQuick
Item {
 id: root; property var mainMenu: root
 Item {id: host; objectName:"MainScreen_grid";property int numRows:3;property int numCols:4
       property real cellWidth:240; property real cellHeight:200;property int count:11; property Item contentItem:null
       Item {id: a} Item {id: b}}
 ExperimentalVideoUi {id: ui;stockRoot:root}
 property bool shown:ui.entryShown
 property bool opened:ui.experimentalOpen
 function change(i:int) {
    if (i===1) host.contentItem=a;
    if (i===2) host.contentItem=b;
    if (i===3) host.count=12;
    if (i===4) {host.count=10;ui.videoMode=true;}
    if (i===5) {ui.videoMode=false;ui.menuAttachment.openRequested();}
    if (i===6) root.state="menu";
    ui.scan();
 }
}''',QUrl.fromLocalFile(str(p/"Harness.qml")))
    if component.isError():raise ValueError(component.errorString())
    obj=component.create()
    assert obj and not obj.property("shown")
    for i,visible in enumerate([True,True,False,True,True,False],1):
        obj.change(i)
        app.processEvents()
        assert obj.property("shown")==visible, i
        if i==5: assert obj.property("opened")
        if i==6: assert not obj.property("opened")
    obj.deleteLater()
print("PASS: photo first open, deferred/replaced grid, occupied slot, video/photo, submenu, route read-back")
