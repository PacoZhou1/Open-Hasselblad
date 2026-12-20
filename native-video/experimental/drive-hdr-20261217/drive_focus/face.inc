    // Photo owns symbol, interval label, geometry, enabled and input permanently.
    // This is a non-interactive child; a missing asset leaves the stock UI drawn.
    Rectangle {
        objectName: "x2vDriveFace"
        parent: root.driveControl || root
        // Keep both one-pixel stock separators outside the painted area.
        anchors.fill: parent
        anchors.margins: 1
        z: 1
        visible: !!root.driveControl && (@SPECIAL@) && glyph.status === Image.Ready
        color: root.driveControl && (root.driveControl.pressed ||
               (root.driveControl.activeFocus && root.driveControl.showHighlight))
               ? Constants.hblOrange : "black"
        Image {
            id: glyph
            objectName: "x2vDriveVideoGlyph"
            anchors.centerIn: parent
            width: 83; height: 83
            sourceSize: Qt.size(83, 83)
            asynchronous: false
            source: @GLYPH@
        }
    }
