"""Manual one-shot controls, included only in non-publishable trials."""
from drive_six import one

def gallery(s):
    s=one(s,'    signal leaveRequested()', '''    signal leaveRequested()
    property bool nextHdr: false
    property bool hdrEnabled: false
    signal nextHdrRequested(bool enable)''')
    anchor='        Text { anchors.centerIn: parent; text: "视频  ·  "'
    return one(s,anchor,'''        Rectangle {
            id: hdrToggle
            objectName: "x2vHdrNextClip"
            anchors.right: parent.right; anchors.rightMargin: 24
            anchors.verticalCenter: parent.verticalCenter
            width: 214; height: 64; radius: 5
            visible: !root.session.active && (root.hdrEnabled || root.nextHdr)
            color: root.nextHdr ? "white" : "transparent"
            border.color: root.nextHdr ? "white" : "#8D8D8D"
            Text {
                anchors.centerIn: parent
                color: root.nextHdr ? "black" : "white"
                text: root.nextHdr ? "取消 HDR" : "下一段 HDR"
                font.pixelSize: 26; font.weight: Font.Medium
            }
            MouseArea {
                anchors.fill: parent; anchors.margins: -9
                onClicked: root.nextHdrRequested(!root.nextHdr)
            }
        }
'''+anchor)

def setting(s):
    s=one(s,'    property bool sixAvailable: false','''    property bool canTryLive: false
    signal tryLive()
    property bool sixAvailable: false''')
    return one(s,'        }\n    }\n    }\n    Column {\n', '''        }
        Item {
            objectName: "x2vMonitor24"
            visible: root.canTryLive
            width: root.width; height: 94
            Text { x: 48; y: 30; text:"HDR 监看"; color:"white"; font.pixelSize:30; font.weight: Font.Medium }
            Text {
                anchors.right: parent.right; anchors.rightMargin:48; y:30
                color:"#C9C9C9"; text:"本次取景  ›"; font.pixelSize:29
            }
            MouseArea {
                anchors.fill:parent; enabled:root.editable && root.canTryLive
                onClicked: root.tryLive()
            }
        }
    }
    }
    Column {
''')

def ui(s):
    s=one(s,'    property bool sixAvailable: false','''    property bool canTryLive: false
    signal tryLive()
    property bool sixAvailable: false''')
    return one(s,'        sixAvailable: root.sixAvailable', '''        canTryLive: root.canTryLive
        onTryLive: { root.experimentalOpen=false; root.tryLive(); }
        sixAvailable: root.sixAvailable''')

def entry(s,fast):
    s=one(s,'        id: videoGallery\n','''        id: videoGallery
        nextHdr: root.hdrTrial
        hdrEnabled: root.mayArmMovie
        onNextHdrRequested: (enable) => {
            if (enable && !root.mayArmMovie) return;
            root.hdrReadback=false;
            root.hdrTrial=enable;
        }
''')
    block=r'''    readonly property bool mayArmMovie: videoGallery.visible && !playbackController.active &&
        playbackController.canOpen && rec.fresh && rec.session==="up" && recorder.videoMode &&
        !rec.usbHold && !root.isUsbQuestion && !rec.busy && !modeTransition.active &&
        !videoHdr.fenced && !videoHdr.draining && !videoHdr.owned && !videoHdr.broken &&
        !HdrStock.Constants.hdrRendering && livePairs.closing && !liveHdr.fenced && !liveHdr.draining
    function clearArm() {
        if (videoGallery.visible && recorder.videoMode && rec.fresh && !rec.usbHold &&
            !root.isUsbQuestion && !modeTransition.active && !rec.busy) return
        if (root.hdrTrial) { root.hdrTrial=false; root.hdrReadback=false }
    }
    Connections {
        target:videoGallery
        function onVisibleChanged() { if (!videoGallery.visible) root.clearArm(); }
    }
    Connections {
        target:playbackController
        function onSelectedClipChanged() {
            var clip=playbackController.selectedClip;
            if (clip && !/\.mov$/i.test(String(clip.source))) { root.hdrTrial=false;root.hdrReadback=false; }
        }
    }
    Timer { interval:240;repeat:true;running:root.hdrTrial; onTriggered:root.clearArm() }
'''
    if fast:
        s=one(s,'                sixAvailable: root.sixAvailable','''                canTryLive: root.mayArmPreview
                onTryLive: root.requestMonitor()
                sixAvailable: root.sixAvailable''')
        block+='''    readonly property bool mayArmPreview: recorder.videoMode && rec.fresh && !rec.busy &&
        rec.session==="up" && rec.profileId==="raw_3920_2946_24" && rec.backendReady &&
        !root.isUsbQuestion && !rec.usbHold && !root.hdrTrial && !videoGallery.visible &&
        !modeTransition.active && !drive.driveVisible && !root.focusMagnify && root.ispView &&
        livePairs.closing && !livePairs.draining && !liveHdr.fenced && !liveHdr.broken &&
        !videoHdr.fenced && !!mainContentLoader.item && !HdrStock.Constants.hdrRendering
    function requestMonitor() {
        if (!mayArmPreview || warmMonitor.running) return
        warmMonitor.targetPid=publishedSourcePid
        warmMonitor.attempt=0
        warmMonitor.restart()
    }
'''
        block+='''    Timer {
        id: warmMonitor
        interval:80; repeat:true
        property int attempt:0
        property int targetPid:0
        onTriggered: {
            if (++attempt>25 || !root.mayArmPreview || root.publishedSourcePid!==targetPid) { stop(); return; }
            if (root.stockState()==="liveview" && livePairs.permitted) {
                stop(); root.beginHdrStandby(); return;
            }
            if (root.stockState()!=="control_screen" && root.stockState()!=="main_menu") {
                if (root.stockState()!=="liveview") stop()
                return
            }
            if (attempt<=6 && !root.settingsOpen) mainContentLoader.item.returnFromVideoMenu()
        }
    }
'''
    return one(s,'    LivePairs {\n',block+'    LivePairs {\n')
