    Timer { id: trackingHint; interval: 2000; repeat: false }
    Rectangle {
        objectName: "trackingDetectionHint"
        z: 100019
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 72
        visible: trackingHint.running && recorder.videoMode && rec.session === "up" &&
                 root.lastAfContext === "viewfinder" && !modeTransition.active &&
                 !noticeText.visible && !videoGallery.visible && !root.settingsOpen &&
                 !!liveviewLoader.item && liveviewLoader.item.touchTracking.identificationBlocksDouble
        width: hintLabel.implicitWidth + 38; height: 50
        radius: 5; color: "#D0101010"
        Text {
            id: hintLabel
            anchors.centerIn: parent
            text: "双击跟踪需关闭人物/动物识别"
            font.pixelSize: 23; font.weight: Font.Medium; color: "white"
        }
    }
