import QtQuick
import QtQuick.Window
import com.hasselblad.constants

Window {
    id: win
    title: "gui"
    objectName: "MainWindow"
    width:1024;height:768
    visibility:Window.FullScreen
    color:"transparent"
    property bool trial:false
    property bool safe:true
    property bool rear:true
    property bool requestPhoto:false
    property bool shared:Constants.hdrRendering
    property bool dark:false
    property bool isOwned: lane.owned
    property bool released: !lane.fenced && !lane.draining && !lane.owned && !lane.view
    property bool layerVisible: lane.showing
    property bool pageLoaded: media_browse_loader.item!==null
    property bool detached: main.x2vBrowseDetached
    property bool trialConflict:false
    property int swaps:lane.view ? lane.view.swaps : 0
    property int taps:0
    property int keys:0
    property var acks:[]
    property int seeks:0
    property int returns:0
    function globals(value){Constants.hdrRendering=value;}
    function snapshot(text) {
        var v=JSON.parse(text);
        v.source=producer.activeSource;v.sessionId=1;v.requestId=1;v.operationEpoch=1;
        v.generation=++producer.lastGeneration;v.phase=producer.lastPhase;
        producer.hdrPair(v);
    }
    function revoke(){producer.hdrPair(null);}
    function setPhase(p){producer.lastPhase=p;}
    onSharedChanged: if (shared && pageLoaded && isOwned) trialConflict=true
    QtObject {
        id: producer
        property bool closing:false
        property bool posting:false
        property string activeSource:"test.mov"
        property int activeSession:1
        property int activeRequest:1
        property int operationEpoch:1
        property int lastGeneration:0
        property string lastPhase:"paused"
        signal hdrPair(var snapshot)
        function releaseHdr(n){win.acks=win.acks.concat([n]);}
    }
    C2HdrWindow {
        id:lane
        active:win.trial
        allowed:win.safe
        rgbSurface:producer
        mainContent:main
    }
    Item {
        id:main
        anchors.fill:parent
        state:"liveview"
        states:[State{name:"liveview"}]
        // INSERT_GATE
        HblLoader {
            id: media_browse_loader
            source:"Photo.qml"
            asynchronous:true
            visible:false
            property bool x2vRequested:win.requestPhoto
            active:x2vRequested && !main.x2vSuspendBrowse
            readonly property bool browseViewActive:false
        }
    }
    QtObject {
        id:mainViewModel
        readonly property bool screenEVF:!win.rear
        readonly property bool showWindow:true
        property QtObject liveview:QtObject {property int screenStatus:win.dark?5:0}
    }
    QtObject { id:stateMachineViewModel;property bool tetheredRemoteStorage:false }
    QtObject {
        id: sessionModel
        property bool active:true
        property bool fresh:true
        property bool ready:true
        property bool canOpen:false
        property bool canSeek:true
        property bool canResume:true
        property bool canPause:false
        property bool catalogReady:true
        property bool positionKnown:true
        property real duration:5
        property real position:2
        property var clips:[]
        property var selectedClip:null
        property string phase:producer.lastPhase
        property string catalogError:""
        property string pendingOp:""
        property string error:""
        function stop(){++win.returns;}
        function seek(s){++win.seeks;}
        function togglePlayback(){++win.taps;}
    }
    VideoGallery {
        objectName:"c2VideoGalleryFixture"
        id: gallery
        anchors.fill:parent
        session:sessionModel
        hdrBehind:lane.showing
        onLeaveRequested: ++win.keys
        playbackSurface: Component { Rectangle { color:"#404040" } }
        Component.onCompleted:forceActiveFocus()
    }
}
