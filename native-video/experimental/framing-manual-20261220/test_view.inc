import QtQuick

Item {
    id: root
    width: 1024; height: 768
    property alias menus: panel.experimentalOpen
    property bool video: true
    property bool magnify: false
    property bool focusMagnify: false
    property bool transition: false
    property bool playback: false
    property bool usb: false
    property bool drawer: false
    property bool standby: false
    property bool filming: false
    property bool hideTabs: false
    property bool showControls: false
    property int hits: 0
    property alias settingsOpen: panel.experimentalOpen
    readonly property alias framingPreferences: videoPrefs
    VideoPreferences { id: videoPrefs }
    RecordingProfiles {
        id: choices
        busy: root.filming
        selectedProfileId: "raw_3920_2946_30"
        backendProfileId: selectedProfileId
        backendReady: true
        durationSeconds: 300
    }
    QtObject {
        id: recorder
        property bool videoMode: root.video
        property bool fresh: true
        property string phase: root.filming ? "recording" : "idle"
        property int frames: root.filming ? 240 : 0
        property int durationTicks: 720000
        property string previewError: ""
    }
    QtObject { id: rec; property string session: root.standby ? "down" : "up"; property bool usbHold: root.usb }
    QtObject { id: drive; property bool driveVisible: root.drawer }
    QtObject { id: modeTransition; property bool active: root.transition }
    Item { id: videoGallery; visible: root.playback }
    QtObject { id: mainContentLoader; property Item item: body }
    Item { id: body; state: root.showControls ? "control_screen" : "liveview" }
    Item {
        id: liveviewLoader
        anchors.fill: parent
        property var item: ({viewModel:{isZoomed:root.magnify}})
        MouseArea { anchors.fill: parent; onClicked: root.hits++ }
    }
    // ART
    // GUIDE
    ExperimentalVideoUi {
        id: panel
        videoPrefs: root.framingPreferences
        guideBand: frameGuide.visible ? Math.round(frameGuide.band * liveviewLoader.scale) : 0
        stockRoot: body
        nativeExposureModel: ({expMode:1,aperture:"5.6",shutterSpeed:"60",isoAndAutoAsString:"200",
                               quickAdjust:0,canSetState:function(s){return true}})
        videoMode: root.video && !root.hideTabs
        galleryOpen: root.playback
        interactionAllowed: true
        recordingProfiles: choices
        sixPhoto: true; sixAvailable: true
        videoIbisEnabled: true
        onHistogramRequested: (v)=>histogramEnabled=v
        onVideoIbisRequested: (v)=>videoIbisEnabled=v
        onGyroExportRequested: (v)=>gyroExportEnabled=v
        onAutoPhocusRequested: (v)=>autoPhocus=v
    }
    RecordingOverlay {
        anchors.fill: parent; z: 100015
        recorder: recorder
        hardwareShutterReady: true
        idleBadgeVisible: false
        visible: !root.settingsOpen && root.video && !root.playback
    }
}
