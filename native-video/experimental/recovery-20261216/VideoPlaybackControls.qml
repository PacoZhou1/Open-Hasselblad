import QtQuick
import "Catalog.js" as Catalog

Item {
    id: root
    required property var player
    signal togglePlayback()
    signal seekRequested(real seconds)
    signal closeRequested()
    readonly property bool toggleEnabled: player.ready &&
        ((player.phase === "playing" && player.canPause) || (player.phase === "paused" && player.canResume))
    readonly property bool seekEnabled: player.ready && player.canSeek && player.duration > 0
    property bool scrubbing: false
    property real seekTarget: 0
    readonly property bool pending: player.pendingOp === "seek"
    readonly property real shown: (scrubbing || pending) ? seekTarget : player.position
    onSeekEnabledChanged: if (!seekEnabled) scrubbing=false
    onVisibleChanged: if (!visible) scrubbing=false
    Rectangle {
        anchors.left: parent.left; anchors.right: parent.right; anchors.bottom: parent.bottom
        height: 80; color: "#A6090A0C"
        Text {
            x: 12; height: 80; width: 104
            text: player.phase === "playing" ? "暂停" : "播放"
            color: root.toggleEnabled ? "white" : "#999999"; font.pixelSize: 25
            horizontalAlignment: Text.AlignHCenter; verticalAlignment: Text.AlignVCenter
            MouseArea {
                objectName: "videoToggleButton"; anchors.fill: parent
                enabled: root.toggleEnabled && !root.scrubbing
                onClicked: root.togglePlayback()
            }
        }
        Text {
            x: 116; height: 80; width: 184
            text: (player.positionKnown ? Catalog.time(root.shown) + " / " : "") + Catalog.time(player.duration)
            color: "#F4F4F4"; font.pixelSize: 22; minimumPixelSize: 16
            fontSizeMode: Text.HorizontalFit
            verticalAlignment: Text.AlignVCenter; horizontalAlignment: Text.AlignHCenter
        }
        Rectangle {
            x: 316; width: Math.max(1,parent.width-456); height: root.scrubbing ? 7 : 5
            anchors.verticalCenter: parent.verticalCenter; radius: 3
            color: "#66FFFFFF"
            Rectangle {
                id: elapsed
                visible: player.positionKnown
                width: player.duration>0 ? parent.width*Math.max(0,Math.min(1,root.shown/player.duration)) : 0
                height: parent.height; color:"white"; radius:3
            }
            Rectangle {
                visible: root.seekEnabled || root.pending
                x: elapsed.width-width/2; anchors.verticalCenter: parent.verticalCenter
                width: root.scrubbing ? 28 : 17; height:width; radius:width/2
                color: "white"
            }
            MouseArea {
                objectName: "videoSeekButton"
                anchors.fill:parent; anchors.topMargin:-32;anchors.bottomMargin:-32
                enabled:root.seekEnabled; preventStealing:true
                function at(x) {return Math.max(0,Math.min(1,x/width))*player.duration;}
                onPressed: mouse => {root.seekTarget=at(mouse.x);root.scrubbing=true;}
                onPositionChanged: mouse => {if(root.scrubbing)root.seekTarget=at(mouse.x);}
                onCanceled:root.scrubbing=false
                onReleased: mouse => {
                    if (!root.scrubbing || !root.seekEnabled) return;
                    root.seekTarget=at(mouse.x);
                    root.seekRequested(root.seekTarget);
                    root.scrubbing=false;
                }
            }
        }
        Text {
            anchors.right: parent.right; anchors.rightMargin: 12
            width: 104; height:80
            text: player.phase==="stopping" ? "正在退出" : "返回"
            color: "#F1F1F1"; font.pixelSize:24
            verticalAlignment:Text.AlignVCenter; horizontalAlignment:Text.AlignHCenter
            MouseArea {
                objectName: "videoCloseButton"; anchors.fill:parent
                enabled: player.phase!=="stopping"; onClicked:root.closeRequested()
            }
        }
    }
}
