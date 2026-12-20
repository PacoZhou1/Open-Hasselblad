"""Drive menu transforms for the pinned D2 GUI. No service patch or direct exposure."""
from pathlib import Path
HERE = Path(__file__).resolve().parent

def one(s,old,new):
    if s.count(old) != 1:
        raise ValueError('unexpected D2 anchor: '+old[:85])
    return s.replace(old,new)

def grid(s):
    s=one(s, '    readonly property var videoProfile:', '''    readonly property bool sixSelected: attached && currentIndex === 7 && entries.length === 8
    readonly property bool special: videoSelected || sixSelected
    readonly property var videoProfile:''')
    s=one(s,'        entries = values;', '''        if (extensionOwner.sixAvailable)
            values.push({nativeIndex:-1, item:null, video:false, six:true});
        entries = values;''')
    s=one(s,'if (attached) currentIndex = recorder.videoMode ? 6 : stockGrid.currentIndex;', '''if (attached)
            currentIndex = extensionOwner.sixSelected && entries.length===8 ? 7 :
                    recorder.videoMode ? 6 : stockGrid.currentIndex;''')
    s=one(s,'(entries[ix].video || entries[ix].item.writable);',
        '''!extensionOwner.sixBusy && (entries[ix].video || entries[ix].six === true ||
                    entries[ix].item.writable);''')
    s=one(s,'        currentIndex = ix;', '''        if (entries[ix].six === true) return extensionOwner.chooseSix(popup);
        if (extensionOwner.sixSelected && !extensionOwner.leaveSix(entries[ix].video)) return false;
        currentIndex = ix;''')
    s=one(s,'if (entry.video) { select(', 'if (entry.video || entry.six === true) { select(')
    s=one(s,'currentIndex < 6 && entries.length === 7','currentIndex < 6 && entries.length >= 7')
    s=one(s,'if (!recorder.videoMode) root.syncSelection();',
          'if (!recorder.videoMode && !root.extensionOwner.sixSelected) root.syncSelection();')
    s=one(s,'    onAttachedChanged: rebuild()', '''    onAttachedChanged: rebuild()
    Connections {
        target: root.extensionOwner
        function onSixAvailableChanged() { root.rebuild(); }
        function onSixSelectedChanged() { root.syncSelection(); }
    }''')
    s=one(s,'when: root.visible && root.videoSelected','when: root.visible && root.special')
    s=one(s,'visible: root.visible && root.videoSelected','visible: root.visible && root.special')
    s=one(s,'text: "录像"; color:', 'text: root.sixSelected ? "4 亿像素" : "录像"; color:')
    s=one(s,'                model: [','''                model: root.sixSelected ? [
                    {label:"拍摄", value:"像素位移 · 6 张 RAW"},
                    {label:"合成", value:"23310 × 17482"},
                    {label:"存储", value:"内置 SSD · DNG"}
                ] : [''')
    s=one(s,'            id: icon','''            id: icon
            readonly property bool six: modelData.six === true''')
    s=one(s,'objectName: modelData.video ?', 'objectName: six ? "x2vSelectSix" : modelData.video ?')
    s=one(s,'text: modelData.video ?', 'text: six ? "4 亿像素" : modelData.video ?')
    s=one(s,'source: modelData.video ?', 'source: six ? Qt.resolvedUrl("assets/x2v_drive_six.png") : modelData.video ?')
    assert s.count('when: modelData.video;')==3
    return s.replace('when: modelData.video;', 'when: modelData.video || icon.six;')

def attach(s):
    s=one(s,'    property int quickAttemptsLeft:', '''    property var stillDrive: null
    readonly property bool sixAvailable: !!stillDrive && stillDrive.available
    readonly property bool sixSelected: !!stillDrive && stillDrive.selected
    readonly property bool sixBusy: !!stillDrive && stillDrive.locked
    function chooseSix(popup) {
        if (!canSwitchMode || !sixAvailable || sixBusy || !stillDrive.select()) return false;
        if (popup && typeof popup.close==="function") popup.close();
        return true;
    }
    function leaveSix(toVideo) {
        return !!stillDrive && stillDrive.leave(toVideo);
    }
    property int quickAttemptsLeft:''')
    s=s.replace('root.videoDrive && !!root.', '(root.videoDrive || root.sixSelected) && !!root.')
    return one(s,'source: "assets/x2v_drive_video.png"',
        'source: root.sixSelected ? "assets/x2v_drive_six.png" : "assets/x2v_drive_video.png"')

def main(s):
    s=one(s,'    property bool sixAvailable: false', (HERE/'six_integration.inc').read_text()+'\n    property bool sixAvailable: false')
    s=one(s,'    function askSix() {\n        if (!sixAllowed) return', '''    function askSix(physical) {
        if (!sixAllowed || sixDrive.committing || sixDrive.entering) return
        if (physical && !sixDrive.ready) return
        if (sixDrive.selected && !sixDrive.matched) { sixNotice("请等待 4 亿模式就绪"); return }''')
    s=one(s,'sixTicket=writeCmd("still_six")','sixTicket=writeCmd(sixDrive.selected ? "still_six_drive" : "still_six")')
    s=one(s,'        id: drive\n','        id: drive\n        stillDrive: sixDrive\n')
    s=one(s,'    function consumeVideoKey(event, released) {','''    function consumeCameraKey(event, released) {
        return root.consumeSixKey(event,released) || root.consumeVideoKey(event,released);
    }
    function consumeVideoKey(event, released) {''')
    s=one(s,'videoKeyHandler:root.consumeVideoKey','videoKeyHandler:root.consumeCameraKey')
    s=one(s,'item.videoHalfPressHandler = root.consumeVideoKey;', 'item.videoHalfPressHandler = root.consumeCameraKey;')
    for released in ('true','false'):
        a='            if (root.consumeVideoHalfPress(event, '+released+')) return;'
        s=one(s,a,'            if (root.consumeSixKey(event,'+released+')) return;\n'+a)
    s=one(s,'        function setVideoMode(value) {','''        function setVideoMode(value) {
            if (value && sixDrive.selected && !sixDrive.leave(true)) return;''')
    a='        readonly property int keyOverride: root.videoShutterOverride\n'
    assert s.count(a)==2
    s=s.replace(a,'''        readonly property int keyOverride: sixDrive.protect ?
            HblmTypes.E_CameraKeyOption_Override : root.videoShutterOverride
''')
    s=one(s,'            item.videoHalfPressHandler = root.consumeCameraKey;', '''            item.videoHalfPressHandler = root.consumeCameraKey;
            item.sixIndicator = Qt.binding(function(){ return sixDrive.selected && sixDrive.photo; });
            item.sixReady = Qt.binding(function(){ return sixDrive.ready; });''')
    s=one(s,'                 sixAvailable:root.sixAvailable,','''                 sixDrive:sixDrive.selected,sixArmed:sixDrive.ready,sixBusy:sixDrive.locked,
                 sixMode:sixDrive.drive,sixRoute:sixDrive.matched,sixGuardAllowed:sixDrive.guardAllowed,
                 sixAvailable:root.sixAvailable,''')
    s=one(s,'case 11: sixDone("请选单张拍摄并返回取景"); break',
        'case 11: sixDone(sixDrive.selected ? "请返回取景并重新选择 4 亿像素" : "请选单张拍摄并返回取景"); break')
    s=one(s,'case 10: sixDone("请检查内置存储和机身状态"); break',
        'case 10: sixDone(FocusProxy.Storage.external_card_status!==2 ? "4 亿像素暂仅支持无卡使用内置 SSD" : "请检查机身状态与 SSD 剩余空间（需大于 4 GiB）"); break')
    return s

def live(s):
    s=one(s,'    property var videoHalfPressHandler: null','''    property var videoHalfPressHandler: null
    property bool sixIndicator: false
    property bool sixReady: false''')
    return one(s,'        videoDriveActive: touchVot.videoMode','''        videoDriveActive: touchVot.videoMode
        sixIndicator: root.sixIndicator
        sixReady: root.sixReady''')

def overlay(s):
    s=one(s,'active: !root.videoDriveActive && root.infoVisible && root.viewModel.isDriveModeWithTimer',
          'active: !root.videoDriveActive && !root.sixIndicator && root.infoVisible && root.viewModel.isDriveModeWithTimer')
    s=one(s,'    property bool videoDriveActive: false','''    property bool videoDriveActive: false
    property bool sixIndicator: false
    property bool sixReady: false''')
    s=one(s,'if (root.videoDriveActive) return false','if (root.videoDriveActive || root.sixIndicator) return false')
    return one(s,'    ScaledImage {\n        id: driveModeIndicator','''    Image {
        id: sixIndicatorIcon
        objectName: "x2vSixLive"
        visible: root.sixIndicator && root.infoVisible && !root.showOnlyBottomRow && !root.viewModel.exposing
        anchors.top: timerIndicatorLoader.top
        anchors.left: parent.left
        anchors.leftMargin: Constants.liveViewBorderNormalMarginX
        width: 64; height: 64
        opacity: root.sixReady ? 1 : 0.46
        source: visible ? Qt.resolvedUrl("assets/x2v_drive_six.png") : ""
        asynchronous: false
    }
    ScaledImage {
        id: driveModeIndicator''')

def supervisor(s):
    s=one(s,'    if [ "$1" = capture ];then','    if [ "$1" = capture ] || [ "$1" = drive ];then')
    return one(s,'        still_six)\n            if ! six_start capture "$id"; then','''        still_six|still_six_drive)
            six_action=capture
            [ "$cmd" != still_six_drive ] || six_action=drive
            if ! six_start "$six_action" "$id"; then''')

def worker(s):
    s=one(s,'[ "$action" = capture ] || exit 33','''case "$action" in
    drive) export X2V_SIX_DRIVE=1;;
    capture) export X2V_SIX_DRIVE=0;;
    *) exit 33;;
esac''')
    return one(s,'''echo "$s"|grep -qx 'drive_mode = E_DriveModes_Single(0)' || exit 11''','''if [ "$action" = drive ];then
    echo "$s"|grep -qx 'drive_mode = E_DriveModes_SelfTimer(2)' ||exit 11
    echo "$s"|grep -qx 'live_view_state = E_LiveViewState_Active(1)' ||exit 11
else
    echo "$s"|grep -qx 'drive_mode = E_DriveModes_Single(0)' ||exit 11
fi''')

def session(s,video):
    # Same native flag parser as the daily drive guard, no debug-option writes.
    guard=video[video.index('drive_number() {'):video.index('drive_guard() {')]
    pre=video[video.index('drive_preflight() {'):video.index('drive_prepare() {')]
    # The still and movie guards deliberately use different OEM drive masks.
    pre=one(pre, 'dg_bits & 64', 'dg_bits & 4')
    policy=guard+pre+'''expected_drive(){
    if [ "${X2V_SIX_DRIVE:-0}" = 1 ];then
        drive_preflight && same drive_mode 'E_DriveModes_SelfTimer(2)' &&
        same forward_input_events 'E_CameraKeyOption_Override(3)' &&
        same live_view_state 'E_LiveViewState_Active(1)' &&
        same stream_group 'E_StreamGroup_Still16bit(0)'
    else
        same drive_mode 'E_DriveModes_Single(0)'
    fi
}
'''
    original="same drive_mode 'E_DriveModes_Single(0)'"
    assert s.count(original)==3
    # Restoration is about the transaction the worker owns, not an unrelated
    # dial selection or the key route during shutdown or morning recovery.
    s=one(s,"    "+original+" &&\n    same multishot_control_mode", "    same multishot_control_mode")
    s=s.replace(original,'expected_drive')
    s=one(s,'healthy(){',policy+'healthy(){')
    s=one(s,'journal requested ||exit 23','''journal requested ||exit 23
if [ "${X2V_SIX_DRIVE:-0}" = 1 ];then
    photo && expected_drive && [ ! -f /tmp/x2v-product/shutdown-requested ] ||exit 22
fi''')
    return s
