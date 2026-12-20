import QtQuick

// The physical selector is independent of the single transaction that captures six RAWs.
// No hardware I/O here: the owner supplies the same camera proxy and AF methods as stock.
Item {
    id: root
    objectName: "x2vSixDrive"
    visible: false
    required property var camera
    required property var focusView
    required property var prefs
    property bool available: false
    property bool video: false
    property bool photo: false
    property bool photoReady: false
    property bool onScreen: false
    property bool awake: false
    property bool busy: false
    property bool captureBusy: false
    property bool committing: false
    property bool selected: false
    property bool entering: false
    property bool fullHeld: false
    property bool halfHeld: false
    property bool halfOwned: false
    property bool inhibited: false
    property bool readyPreference: false
    property bool guardAllowed: false
    // The stock SlowBurst protector used by video forces a 14-bit readout.
    // The still-only guard keeps the 16-bit path and hands both keys to us.
    property int guardMode: 2
    property int requestedOverride: 3
    property int manualFocus: 8
    property int keepSession: 1
    property int armGeneration: 0
    property int previous: -1
    property bool waitingRoute: false
    readonly property bool protect: selected && photo && awake
    readonly property bool matched: protect && camera.drive_mode===guardMode &&
        camera.forward_input_events===requestedOverride
    readonly property bool ready: matched && available && guardAllowed && photoReady && onScreen &&
        !busy && !entering && !captureBusy && !inhibited
    readonly property bool locked: committing || captureBusy || entering
    signal requestPhoto()
    signal requestExposure()
    signal notify(string message)
    signal telemetry(string action)

    function stopHalf() {
        if (!halfOwned) return;
        halfOwned=false;
        if (photo && focusView) focusView.doStop_session();
    }
    function clearPending() {
        dispatch.stop();
        committing=false;
        stopHalf();
    }
    function abort(message) {
        clearPending();
        if (message) notify(message);
    }
    function discardKeys() {
        clearPending();
        // A held press must be released before the next group can start.
        if (fullHeld || halfHeld) inhibited=true;
    }
    function readSelection(enabled) {
        if (readyPreference) return;
        readyPreference=true;
        if (enabled && !video && available && photo && camera.drive_mode===guardMode && guardAllowed)
            begin();
    }
    function select() {
        if (!available || busy || locked || !awake) return false;
        if (!readyPreference) { notify("正在读取驱动设置"); return false; }
        if (selected) return true;
        if (!guardAllowed) { notify("当前设置不支持 4 亿像素"); return false; }
        begin();
        if (video) requestPhoto();
        return true;
    }
    function begin() {
        ++armGeneration;
        previous=-1;
        fullHeld=false;halfHeld=false;inhibited=false;waitingRoute=false;
        entering=true;
        selected=true;
        deadline.interval=55000;
        deadline.restart();
        Qt.callLater(arm);
    }
    function arm() {
        if (!selected || !awake || !photo || !photoReady || busy || !guardAllowed || !available) return;
        if (previous===-1) {
            previous=camera.drive_mode;
            if (previous<0 || previous>6) { fail(); return; }
            if (previous!==guardMode) camera.drive_mode=guardMode;
        }
        if (entering && !waitingRoute) {
            waitingRoute=true;
            deadline.interval=2600;
            deadline.restart();
        }
        ensureRoute();
        if (matched && entering) {
            deadline.stop();
            entering=false;
            prefs.save(true);
            telemetry("armed");
        }
    }
    function ensureRoute() {
        if (!protect || !guardAllowed || !available || !photoReady || busy) return;
        if (camera.forward_input_events!==requestedOverride)
            camera.forward_input_events=requestedOverride;
    }
    function relinquish(restore) {
        ++armGeneration;
        deadline.stop();
        discardKeys();
        entering=false;
        selected=false;
        prefs.save(false);
        if (photo && camera.drive_mode===guardMode && restore) {
            camera.drive_mode=(previous>=0 && previous<=6 && previous!==guardMode) ? previous : 0;
        }
        if (photo && camera.forward_input_events===requestedOverride) camera.forward_input_events=0;
        previous=-1;
        telemetry("leave");
    }
    function leave(toVideo) {
        if (locked || busy) return false;
        if (selected) relinquish(toVideo===true);
        return true;
    }
    function fail() {
        if (selected) relinquish(true);
        notify("未能进入 4 亿像素，请重新选择");
    }
    function press(half,released,repeat) {
        if (!selected || !photo) return false;
        if (repeat) return true;
        if (released) {
            if (half) {
                halfHeld=false;
                if (!committing) stopHalf();
            } else fullHeld=false;
            if (!halfHeld && !fullHeld) inhibited=false;
            return true;
        }
        if (half ? halfHeld : fullHeld) return true;
        if (half) halfHeld=true;
        else fullHeld=true;
        if (!ready || committing) {
            if (!half && !entering && onScreen && !committing && !captureBusy &&
                    !inhibited && !busy && !guardAllowed) notify("暂时无法拍摄 4 亿像素");
            return true;
        }
        if (half) {
            if (focusView && camera.focus_mode!==manualFocus && !halfOwned) {
                halfOwned=true;
                focusView.doFindFocusExtended(keepSession);
            }
            return true;
        }
        committing=true;
        dispatch.generation=armGeneration;
        dispatch.began=Date.now();
        dispatch.restart();
        return true;
    }
    Timer {
        id: dispatch
        property int generation
        property double began
        interval: 32; repeat: true
        onTriggered: {
            if (!root.ready || generation!==root.armGeneration || !root.committing) {
                root.abort(""); return;
            }
            // A quick full press must not cancel an AF-S search mid-way.
            if (root.halfOwned && root.camera.find_focus_extended_active &&
                    root.camera.focus_mode!==4) {
                if (Date.now()-began>1400) root.abort("请先对焦再拍摄");
                return;
            }
            if (root.halfOwned) root.stopHalf();
            if (root.camera.find_focus_active || root.camera.find_focus_extended_active ||
                root.camera.stop_session_active || root.camera.do_exposure_active ||
                root.camera.exposures_processing_counter!==0) {
                if (Date.now()-began>1400) root.abort("请等待对焦或写入完成");
                return;
            }
            stop();
            root.committing=false;
            root.requestExposure();
        }
    }
    Timer { id:deadline; interval: 55000; onTriggered: if (root.entering) root.fail() }
    Timer {
        interval:400; repeat:true
        running: root.protect && (!root.matched || root.entering)
        onTriggered: root.arm()
    }
    readonly property int drive: camera ? camera.drive_mode : -1
    onDriveChanged: {
        if (!selected || !photo || !awake) return;
        if (entering) Qt.callLater(arm);
        else if (drive!==guardMode) relinquish(false);
    }
    onPhotoReadyChanged: if (photoReady && selected) Qt.callLater(arm)
    onMatchedChanged: {
        if (!matched) {
            discardKeys();
            if (protect) Qt.callLater(ensureRoute);
        } else if (entering) Qt.callLater(arm);
    }
    onOnScreenChanged: if (!onScreen) discardKeys()
    onAwakeChanged: { if (!awake) discardKeys(); else if (selected) Qt.callLater(arm); }
    onPhotoChanged: { if (!photo) discardKeys(); else if (selected) Qt.callLater(arm); }
    onVideoChanged: if (video && selected && !entering) relinquish(false)
    onGuardAllowedChanged: if (!guardAllowed && selected && awake && photo && !captureBusy) fail()
    onCaptureBusyChanged: if (!captureBusy && selected) Qt.callLater(arm)
    onBusyChanged: if (busy) discardKeys()
    onReadyChanged: if (!ready && committing) abort("")
    Component.onDestruction: clearPending()
}
