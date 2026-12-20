    property var pendingBtReturn: null
    function btReturnSnapshot() {
        var away = modeTransition.active || rec.usbHold || rec.busy || drive.driveVisible ||
            videoGallery.visible || root.settingsOpen || root.videoMenuPending ||
            root.pendingRecordAfterExposure !== null || bodyKeys.startCommandPending ||
            recorder.stopNeedsRetry || !!root.shutterAwait || !!root.shutterQueuedEdges ||
            root.isoWbShown || root.menuHeld ||
            FocusProxy.System.system_state !== HblmTypes.E_SystemState_Active
        var ready = !away && root.guardWritable && rec.backendReady &&
            bodyKeys.hardwareShutterReady && bodyKeys.idle && profileSelection.canRecord &&
            root.inputRoute === root.videoShutterOverride && !!mainContentLoader.item &&
            FocusProxy.Gui.popup_state === HblmTypes.E_GuiPopupState_None
        return {pid:root.publishedSourcePid,profile:rec.profileId,phase:rec.phase,
                video:recorder.videoMode && rec.mode === "video",up:rec.session === "up",
                command:root.cmdCount,gesture:root.menuGesture,routedAway:away,ready:ready}
    }
    function observeBtPage(before, page) {
        if (!pendingBtReturn && page !== "bt_connection_request") return
        var t=Date.now(), v=btReturnSnapshot()
        if (page === "bt_connection_request")
            pendingBtReturn=BtReturn.arm(before,page,v,t)
        else
            pendingBtReturn=BtReturn.leave(pendingBtReturn,before,page,v,t)
    }
    Timer {
        interval:120; repeat:true
        running: !!root.pendingBtReturn && !!root.pendingBtReturn.returned
        onTriggered: {
            var action=BtReturn.step(root.pendingBtReturn, root.stockState(),
                                    root.btReturnSnapshot(), Date.now())
            if (action === "wait") return
            // Consume intent before any synchronous screen-change signal.
            root.pendingBtReturn=null
            if (action === "request" && mainContentLoader.item.returnFromVideoMenu())
                root.uiLog("bt_return_viewfinder", {pid:root.publishedSourcePid})
        }
    }
