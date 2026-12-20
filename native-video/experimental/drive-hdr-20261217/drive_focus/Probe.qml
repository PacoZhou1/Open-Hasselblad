import QtQuick
import "candidate" as Candidate
import "STOCK/components/buttons" as Buttons

Item {
    id: root
    width: 1024; height: 768
    property bool startVideo: true
    property bool timerMode: false
    property bool activeButton: true
    property bool allowed: true
    property bool useStock: true
    property bool six: false
    property int clicks: 0
    property int meterClicks: 0
    property var control: drive.driveControl
    property var attach: drive
    property alias camera: recorder
    property string icon: timerMode ? "image://svg/ic_controlscreen_drive_mode_selftimer" :
                                      "image://svg/ic_controlscreen_drive_mode_single"
    QtObject {
        id: recorder
        property bool fresh: true
        property bool videoMode: root.startVideo
    }
    QtObject { id: photo; property bool selected: root.six; property bool available: true; property bool locked: false }
    Loader {
        id: view
        active: root.activeButton
        onLoaded: drive.scan()
        sourceComponent: Item {
            width: 1024; height: 768
            MouseArea { x:122; y:646.4; width:121.6; height:121.6; onClicked: ++root.meterClicks }
            Item {
                x:244; y:646.4
                height:121.6; width:Math.max(height, control.width)
                Buttons.BracketedCameraControl {
                    id: control
                    objectName: "ControlScreen_driveControl"
                    height: parent.height
                    anchors.centerIn: parent
                    symbol: root.icon
                    enabled: root.allowed
                    forceBackground: pressed
                    extraContent: root.timerMode ? extra : null
                    Loader {
                        id: extra; active:root.timerMode
                        sourceComponent: Item {width:88; height:44}
                    }
                    onClicked: ++root.clicks
                }
            }
        }
    }
    Candidate.DriveAttach {id:drive;stockRoot:root.useStock ? view.item : null; recorder:recorder}
}
