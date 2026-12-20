import QtQuick
import QtQuick.Window
import com.hasselblad.constants
import "StreamPair.js" as Pair

// Mount only in an existing authorized video content item. No Window is
// created; no photo-browser lookup or global mode/brightness assignment.
Item {
    id: stream
    objectName: "x2vVideoPanel"
    anchors.fill: parent
    required property var rgbSurface
    required property var displayWindow
    required property var lutImage
    required property bool rearPlayback
    readonly property string prefix: "file:///tmp/x2v-prr-hdr/"
    property var front: null
    property var pending: null
    property var queued: null
    property int epoch: 0
    property double seenSerial: 0
    property int presented: 0
    property int skipped: 0
    property int committed: 0
    property int swappedSerial: 0
    readonly property string activeLut: String(Constants.hdrFullsizeLut || "")
    readonly property bool permitted: visible && rearPlayback && Constants.hdrRendering===true &&
        !!displayWindow && Window.window===displayWindow && displayWindow.visible &&
        displayWindow.visibility===Window.FullScreen && displayWindow.title!=="playback" &&
        displayWindow.title!=="ftgVideo" && displayWindow.objectName!=="MainWindow" &&
        displayWindow.objectName!=="fullWindow" && !!lutImage && lutImage.Window.window===displayWindow &&
        lutImage.status===Image.Ready && lutImage.hasRetainedContent && lutImage.width>0 &&
        activeLut.indexOf("image://lutstore/")===0 && String(lutImage.source)===activeLut &&
        Constants.panelHeadRoom>0 && isFinite(Constants.panelHeadRoom) &&
        String(Constants.imageFragmentShaderFilename)==="qrc:/shaders/photo.frag.qsb"
    readonly property bool matched: !!front && permitted && current(front.snap,true)
    readonly property int shownIndex: matched ? front.snap.frameIndex : -1
    readonly property int shownSerial: matched ? front.snap.serial : 0
    Component { id: slot; StreamFrame {} }

    function current(p,allowEarlier) {
        var s=rgbSurface;
        if (!p || !s || s.closing || s.posting || s.activeSession<0 ||
            !s.activeSource || s.activeSource!==p.source || s.activeSession!==p.sessionId ||
            s.operationEpoch!==p.operationEpoch || s.activeRequest!==p.requestId ||
            s.lastPhase!==p.phase ||
            ["playing","paused","ended"].indexOf(p.phase)<0) return false;
        if (p.generation===s.lastGeneration) return true;
        return allowEarlier && p.phase==="playing" && p.generation<s.lastGeneration &&
               s.lastGeneration-p.generation<=2;
    }
    function drop(v) {
        if (!v || !Number.isSafeInteger(v.serial) || v.serial<=0) return;
        ++skipped;
        rgbSurface.releaseHdr(v.serial);
    }
    function clear(reason) {
        ++epoch;
        deadline.stop();
        freshness.stop();
        var a=front,b=pending,c=queued;
        pending=null;queued=null;front=null;
        if (a) a.retire();
        if (b) b.retire();
        if (c) drop(c);
        if (a || b || c)
            console.info("X2V_HDR_STREAM",JSON.stringify({event:"clear",reason:reason,epoch:epoch,
                                                          committed:committed,swaps:presented,skipped:skipped}));
    }
    function accept(v) {
        if (!v) {clear("producer-withdrew");return;}
        if (!Number.isSafeInteger(v.serial) || v.serial<=0) {clear("bad-serial");return;}
        if (v.serial<=seenSerial) return;
        seenSerial=v.serial;
        if (!permitted || !Pair.shape(v) || !current(v,false)) {drop(v);return;}
        if (front && (!current(front.snap,true) || front.snap.phase!==v.phase)) clear("timeline");
        if (pending && (!current(pending.snap,true) || pending.snap.phase!==v.phase)) clear("late-load");
        if (pending) {
            if (queued) drop(queued);
            queued=v;
        } else load(v);
    }
    function load(v) {
        if (!permitted || !current(v,false)) {drop(v);return;}
        pending=slot.createObject(stream,{channel:stream,provider:rgbSurface,snap:v,
                                          prefix:prefix,table:lutImage,epoch:epoch});
        if (!pending) {drop(v);return;}
        deadline.interval=v.phase==="playing" ? 150 : 2200;
        deadline.start();
    }
    function more() {
        if (queued && !pending) {
            var v=queued;queued=null;
            load(v);
        }
    }
    function reject(view,reason) {
        if (view===front) {clear(reason);return;}
        if (view!==pending) return;
        deadline.stop();
        pending=null;
        ++skipped;
        view.retire();
        more();
    }
    function commit(view) {
        if (view!==pending || view.epoch!==epoch) return;
        if (!permitted || !view.complete || !current(view.snap,true)) {
            reject(view,"expired-load"); return;
        }
        deadline.stop();
        var previous=front;
        pending=null;
        front=view;
        ++committed;
        if (previous) previous.retire();
        if (view.snap.phase==="playing") freshness.restart();
        displayWindow.requestUpdate();
        more();
    }
    Timer {
        id: deadline
        onTriggered: if(stream.pending) stream.reject(stream.pending,"load-timeout")
    }
    Timer { id: freshness; interval: 160; onTriggered: stream.clear("motion-timeout") }
    Connections {
        target: stream.rgbSurface
        function onHdrPair(snapshot) { stream.accept(snapshot); }
    }
    Connections {
        target: stream.displayWindow
        enabled: stream.matched && stream.swappedSerial!==stream.shownSerial
        function onFrameSwapped() {
            if (!stream.matched || stream.swappedSerial===stream.shownSerial) return;
            stream.swappedSerial=stream.shownSerial;
            ++stream.presented;
        }
    }
    onPermittedChanged: if(!permitted) clear("output")
    onActiveLutChanged: clear("table")
    onMatchedChanged: if(front && !matched) Qt.callLater(checkFront)
    function checkFront() { if(front && !matched) clear("stale") }
    Component.onDestruction: clear("destroyed")
}
