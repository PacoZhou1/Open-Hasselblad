import QtQuick
import QtQuick.Window
import com.hasselblad.constants

Window {
    id: lane
    objectName: "SyntheticVideoDisplay"
    title: "fixture-video"
    visibility: Window.FullScreen
    property bool rear: true
    property bool hbm: true
    property int sequence: 0
    property int generation: 0
    property string mode: "playing"
    property int epoch: 1
    property string clip: "test.mov"
    property bool ok: true
    property var releases: []
    property var pairs: []
    property bool active: true
    Binding { target:Constants; property:"hdrRendering"; value:lane.hbm }
    Binding { target:Constants; property:"panelHeadRoom"; value:2 }
    Binding { target:Constants; property:"failure"; value:!lane.ok }
    Image {
        id: table
        visible: false
        property bool hasRetainedContent: status===Image.Ready
        source: Constants.hdrFullsizeLut
    }
    QtObject {
        id: surface
        property int activeSession:1
        property int activeRequest:lane.epoch
        property int operationEpoch:lane.epoch
        property string activeSource:lane.clip
        property int lastGeneration:lane.generation
        property string lastPhase:lane.mode
        property bool closing:false
        property bool posting:false
        signal hdrPair(var snapshot)
        function releaseHdr(serial) {lane.releases=lane.releases.concat([serial]);}
    }
    Loader {
        id: host
        anchors.fill:parent
        active:lane.active
        sourceComponent:VideoPanel {
            rgbSurface:surface
            displayWindow:lane
            rearPlayback:lane.rear
            lutImage:table
        }
    }
    function clear() {surface.hdrPair(null);}
    function feed(json) {
        var p=JSON.parse(json);
        p.source=clip;p.phase=mode;p.sessionId=1;p.requestId=epoch;
        p.operationEpoch=epoch;p.generation=++generation;
        if(p.stale)p.requestId--;
        surface.hdrPair(p);
    }
}
