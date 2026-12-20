    // Only in a temporary diagnostic run, never in normal mode.
    function sampleDrive(why) {
        var win = root.Window.window, c = root.driveControl, m = root.controlScreenModel;
        if (!win || typeof win.uiLog !== "function") return;
        var s = {event:why, video:videoDrive, menu:driveVisible};
        if (m) {
            s.allowed = m.canSetState("drive_mode");
            s.state = m.mainState;
            s.available = m.canShowDriveMode;
        }
        if (c) {
            var pt = c.mapToItem(null,0,0);
            s.box = [pt.x,pt.y,c.width,c.height];
            s.area = c.parent ? [c.parent.width,c.parent.height] : [];
            s.content = c.childrenRect.width;
            s.enabled = c.enabled;
            s.visible = c.visible;
            s.pressed = c.pressed;
            s.icon = String(c.symbol);
        }
        win.uiLog("drive_diag",s);
    }
    Connections {
        target: root.Window.window; ignoreUnknownSignals: true
        function onCurrentObservationChanged() { root.sampleDrive("snapshot"); }
    }
    Connections {
        target: root.driveControl; ignoreUnknownSignals:true
        function onPressedChanged() { root.sampleDrive("press"); }
        function onClicked() { root.sampleDrive("click"); }
        function onWidthChanged() { root.sampleDrive("width"); }
        function onEnabledChanged() { root.sampleDrive("enabled"); }
    }
    onDriveControlChanged: sampleDrive("found")
    onDriveVisibleChanged: sampleDrive("popup")
