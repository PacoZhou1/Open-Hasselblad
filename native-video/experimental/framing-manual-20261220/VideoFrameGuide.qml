import QtQuick

// The transparent GUI sits above the ISP plane. This item is below all controls.
Item {
    id: guide
    objectName: "x2vVideoFrameGuide"
    property real ratio: 0
    readonly property int band: ratio > 0
        ? Math.max(0, Math.round((height - width / ratio) / 2)) : 0
    enabled: false
    Rectangle {
        width: parent.width; height: guide.band
        color: "#bc000000"
    }
    Rectangle {
        anchors.bottom: parent.bottom
        width: parent.width; height: guide.band
        color: "#bc000000"
    }
}
