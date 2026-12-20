    // A menu press is for navigation, not a synthetic shutter or AF command.
    property int menuGesture: 0
    property bool menuHeld: false
    property bool menuDrain: false
    // Do not permanently block the native counter if focus changed on key-up.
    // A new detent restarts normal input earlier than the lost-release watchdog.
    Timer {
        interval: 3000
        running: root.menuHeld
        onTriggered: root.releaseMenuHalf()
    }
    function releaseMenuHalf() {
        if (!root.menuHeld) return;
        root.menuHeld = false;
        ++root.menuGesture;
    }
    function skipMenuCounter(sample, valid) {
        if (!root.menuDrain) return false;
        // The native full press and the GUI release use different channels.
        // Drain one *successful read started after* release. An in-flight read
        // or an empty reply must not re-arm a delayed full-press start.
        var skip = bodyKeys.idle && !bodyKeys.startCommandPending &&
                   !recorder.stopNeedsRetry && !root.shutterAwait;
        if (valid && !root.menuHeld && sample === root.menuGesture) root.menuDrain = false;
        return skip;
    }
    function videoMenuHalf() {
        if (root.menuHeld && root.stockState() === "liveview") {
            root.menuHeld = root.menuDrain = false;
            ++root.menuGesture;
            return false;
        }
        if (!root.guardWritable || !rec.backendReady || !recorder.videoMode ||
                !bodyKeys.hardwareShutterReady || modeTransition.active ||
                root.videoMenuPending || root.isoWbShown || videoGallery.visible ||
                drive.driveVisible || root.pendingRecordAfterExposure !== null ||
                bodyKeys.startCommandPending || recorder.stopNeedsRetry ||
                root.shutterAwait || root.shutterQueuedEdges ||
                (rec.phase !== "idle" && rec.phase !== "saved") ||
                !profileSelection.canRecord || !bodyKeys.idle ||
                !mainContentLoader.item || FocusProxy.Gui.popup_state !== HblmTypes.E_GuiPopupState_None)
            return false;
        if (root.settingsOpen && !experimentalUiLoader.item.menuReturnAllowed) return false;
        if (!mainContentLoader.item.returnFromVideoMenu()) return false;
        ++root.menuGesture;
        root.menuHeld = root.menuDrain = true;
        root.afNavigationUntil = 0;
        root.uiLog("video_menu_return", {pid:root.publishedSourcePid});
        return true;
    }
