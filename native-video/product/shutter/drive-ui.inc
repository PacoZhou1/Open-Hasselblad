    // Keep the OEM press target and native layout. Video owns presentation only.
    property Item driveControl: null
    readonly property bool videoDrive: !!recorder && recorder.videoMode
    property Item driveExtra: null
    Binding {
        target: root.driveControl
        property: "symbol"
        value: ""
        when: root.videoDrive && !!root.driveControl
        restoreMode: Binding.RestoreBindingOrValue
    }
    Binding {
        target: root.driveExtra
        property: "active"
        value: false
        when: root.videoDrive && !!root.driveExtra
        restoreMode: Binding.RestoreBindingOrValue
    }
    Binding {
        target: root.driveControl
        property: "width"
        value: root.driveControl ? Math.max(83, root.driveControl.height) : 83
        when: root.videoDrive && !!root.driveControl
        restoreMode: Binding.RestoreBindingOrValue
    }
    Image {
        objectName: "x2vDriveVideoGlyph"
        parent: root.driveControl || root
        anchors.centerIn: parent
        z: 1
        visible: root.videoDrive && !!root.driveControl
        width: 83; height: 83
        sourceSize: Qt.size(83, 83)
        asynchronous: false
        source: "assets/x2v_drive_video.png"
    }
