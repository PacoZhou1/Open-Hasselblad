    // Temporary observer. Query the true full-size LUT while still in the
    // regular UI. No gain request, brightness change or new visible item.
    readonly property string x2vTableKey: String(Constants.hdrFullsizeLut)
    property double x2vTableTime: 0
    property string x2vTableHistory: ""
    onX2vTableKeyChanged: {
        x2vTableTime=Date.now();
        x2vTableHistory=(x2vTableHistory+"|"+x2vTableTime+":"+x2vTableKey).slice(-340);
    }
    function x2vPanelSnapshot(){
        return {key:x2vTableKey,ms:x2vTableTime,history:x2vTableHistory,
            active:Constants.hdrRendering,head:Constants.panelHeadRoom,state:root.state,
            same:Constants.window===Window.window,evf:!!mainViewModel.screenEVF,
            visible:!!mainViewModel.showWindow,photo:!!media_browse_loader.item,
            detached:x2vBrowseDetached,wanted:x2vBrowseWanted,allow:x2vVideoPageSafe};
    }
    function x2vAskBrowse(){
        if (!root.visible || root.state!=="liveview" || mainViewModel.screenEVF ||
            !mainViewModel.showWindow || media_browse_loader.visible || x2vSuspendBrowse) return;
        mainViewModel.toggle_screen("browse_view",{});
    }
