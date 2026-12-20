"""Source-only C2 camera UI edits. Preserve both stock activation requests."""

PROPS='''
    property bool x2vSuspendBrowse: false
    readonly property bool x2vBrowseWanted: media_browse_loader.x2vRequested
    readonly property bool x2vBrowseEnabled: media_browse_loader.active
    readonly property bool x2vBrowseLoaded: !!media_browse_loader.item
    readonly property bool x2vBrowseDetached: !media_browse_loader.active &&
        !media_browse_loader.item && media_browse_loader.status===Loader.Null
    readonly property bool x2vVideoPageSafe: root.visible && mainViewModel.showWindow &&
        !mainViewModel.screenEVF && !media_browse_loader.visible &&
        !media_browse_loader.browseViewActive && !stateMachineViewModel.tetheredRemoteStorage &&
        (root.state==="liveview" || root.state==="control_screen") &&
        mainViewModel.liveview.screenStatus!==HblmTypes.E_ScreenStatus_Fading &&
        mainViewModel.liveview.screenStatus!==HblmTypes.E_ScreenStatus_Off
'''


def content(s):
    tag='    property bool videoHandoffControlled: false'
    assert s.count(tag)==1 and s.count('media_browse_loader.active = true')==2
    s=s.replace(tag,tag+PROPS)
    s=s.replace('media_browse_loader.active = true','media_browse_loader.x2vRequested = true')
    a=s.index('            id: media_browse_loader')
    b=s.index('            onLoaded:',a)
    block=s[a:b]
    assert block.count('            active: false')==1
    return s[:a]+block.replace('            active: false','''            property bool x2vRequested: false
            active: x2vRequested && !root.x2vSuspendBrowse''')+s[b:]


def one(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new)


def gallery(s):
    s=one(s,'    color: "#080808"','''    property bool hdrBehind: false
    color: hdrBehind ? "transparent" : "#080808"''')
    for name in ('header','grid'):
        tag='        id: '+name+'\n'
        s=one(s,tag,tag+'        opacity: root.hdrBehind ? 0 : 1\n')
    s=one(s,'anchors.fill: grid; color: "#E5080808"',
          'anchors.fill: grid; color: "#E5080808"; opacity: root.hdrBehind ? 0 : 1')
    s=one(s,'color: "black"; visible: session.active',
          'color: root.hdrBehind ? "transparent" : "black"; visible: session.active')
    return one(s,'Loader { anchors.fill: parent; sourceComponent: root.playbackSurface }',
               'Loader { anchors.fill: parent; sourceComponent: root.playbackSurface; opacity: root.hdrBehind ? 0 : 1 }')


def main(s,active='false',diagnostic='false',allowed='true'):
    tag='    VideoGallery {\n        id: videoGallery'
    s=one(s,tag,'''    readonly property var x2vPrrSource: rgbSurface
    C2HdrWindow {
        id: videoHdr
        mainContent: mainContentLoader.item
        rgbSurface: root.x2vPrrSource
        active: ('''+active+''')
        diagnostic: ('''+diagnostic+''')
        allowed: ('''+allowed+''') && recorder.videoMode && videoGallery.visible &&
            playbackController.active && playbackController.ready && !playbackController.error &&
            !modeTransition.active && !root.settingsOpen && !root.shutterAwait &&
            !root.sixWaiting && !root.x2vPrrSource.closing &&
            recorder.phase!=="recording" && recorder.phase!=="finalizing" &&
            FocusProxy.Gui.popup_state===HblmTypes.E_GuiPopupState_None
    }
'''+tag+'\n        hdrBehind: videoHdr.showing')
    for name in ('liveviewLoader','mainContentLoader'):
        marker='        id: '+name+'\n'
        s=one(s,marker,marker+'        opacity: videoHdr.showing ? 0 : 1\n')
    return s
