    // Test only. No automatic acquisition, including after leaving Playback.
    LivePairs {
        id: livePairs
        sourcePid: root.publishedSourcePid
        permitted: recorder.videoMode && rec.session==="up" && rec.profileId==="raw_3920_2946_24" &&
            (rec.phase==="idle" || rec.phase==="saved") && rec.fresh && rec.backendReady &&
            !root.hdrTrial && !videoHdr.fenced && !videoHdr.owned && !videoHdr.draining &&
            !videoGallery.visible && !playbackController.active && !modeTransition.active &&
            !root.settingsOpen && !drive.driveVisible && !root.focusMagnify && root.ispView &&
            !root.shutterAwait && !root.firstWanted && !root.sixWaiting && !root.isUsbQuestion &&
            !rec.usbHold && !rec.busy && root.stockState()==="liveview" &&
            !!mainContentLoader.item && mainContentLoader.item.x2vVideoPageSafe &&
            FocusProxy.System.system_state===HblmTypes.E_SystemState_Active &&
            FocusProxy.Gui.popup_state===HblmTypes.E_GuiPopupState_None
        onWithdrawn: function(why) {
            root.uiLog("live_hdr_end",{why:why,received:received,stale:tooLate,skipped:skipped})
        }
    }
    C2HdrWindow {
        id: liveHdr
        mainContent: mainContentLoader.item
        rgbSurface: livePairs
        active: !livePairs.closing
        allowed: livePairs.permitted
        diagnostic: true
        onTrialEnded: function(why) { livePairs.close(why); }
    }
    function beginHdrStandby() {
        if (!livePairs.permitted || liveHdr.owned || liveHdr.broken || liveHdr.fenced ||
            liveHdr.draining || liveHdr.view || HdrStock.Constants.hdrRendering) return false;
        return livePairs.begin()
    }
