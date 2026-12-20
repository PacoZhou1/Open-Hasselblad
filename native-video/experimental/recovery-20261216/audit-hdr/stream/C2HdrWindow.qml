import QtQuick
import QtQuick.Window
import com.hasselblad.constants
import "StreamPair.js" as Pair

Item {
    id: lane
    objectName: "x2vC2Controller"
    property bool active: false
    property bool allowed: false
    property bool diagnostic: false
    required property var rgbSurface
    required property var mainContent
    property var view: null
    property var job: null
    property bool owned: false
    property bool fenced: false
    property bool draining: false
    property bool settling: false
    property bool broken: false
    property int gateEpoch: 0
    property int restoredSwaps: 0
    property double lastSerial: 0
    readonly property var mainWindow: Window.window
    readonly property bool pageOK: active && allowed && visible && mainContent &&
                                    mainContent.x2vVideoPageSafe && !!mainWindow && mainWindow.visible
    readonly property bool exclusive: fenced && !!mainContent && mainContent.x2vSuspendBrowse &&
                                     mainContent.x2vBrowseDetached
    readonly property bool current: !!job && matches(job)
    readonly property bool usable: pageOK && exclusive && current && !draining && !broken
    readonly property bool showing: usable && owned && Constants.hdrRendering &&
                                    !!view && view.ready && view.visible
    Binding {
        target: lane.mainContent
        property: "x2vSuspendBrowse"
        when: !!lane.mainContent && lane.fenced
        value: true
        restoreMode: Binding.RestoreBindingOrValue
    }
    function matches(v) {
        var s=rgbSurface;
        return !!s && !!v && !s.closing && !s.posting && s.activeSession>=0 &&
               !!s.activeSource && v.source===s.activeSource && v.sessionId===s.activeSession &&
               v.requestId===s.activeRequest && v.operationEpoch===s.operationEpoch &&
               v.generation===s.lastGeneration && v.phase===s.lastPhase &&
               (v.phase==="paused" || v.phase==="ended");
    }
    function note(event) {
        console.info("X2V_C2_WINDOW", JSON.stringify({
            event:event,t:Date.now(),epoch:gateEpoch,serial:job?job.serial:0,
            frame:job?job.frameIndex:-1,phase:job?job.phase:"",
            active:active,allowed:allowed,safe:pageOK,owned:owned,showing:showing,
            requested:Constants.hdrRendering,headroom:Constants.panelHeadRoom,
            fenced:fenced,detached:exclusive,browseWanted:!!mainContent&&mainContent.x2vBrowseWanted,
            blocked:broken,draining:draining,restoredSwaps:restoredSwaps,
            hostActive:!!mainWindow&&mainWindow.active,
            hostFocus:!!mainWindow && !!mainWindow.activeFocusItem,
            suspended:!!mainContent && mainContent.x2vSuspendBrowse,
            browseActive:!!mainContent && mainContent.x2vBrowseEnabled,
            browseReady:!!mainContent && mainContent.x2vBrowseLoaded,
            surface:!!view&&view.visible,role:view?view.title:"",swaps:view?view.swaps:0,
            shader:view?view.shaderState:-1,input:"main",automaticBacklightUntouched:true
        }));
    }
    function discard(v) {
        if(v && Number.isSafeInteger(v.serial) && v.serial>0 && rgbSurface)
            rgbSurface.releaseHdr(v.serial);
    }
    function offer(v) {
        if (!v) { leave("withdrawn"); return; }
        if (v.serial<=lastSerial) return;
        if (Number.isSafeInteger(v.serial)) lastSerial=v.serial;
        if (!pageOK || broken || !Pair.shape(v) || !matches(v) ||
            (Constants.hdrRendering && !owned)) {
            discard(v);
            note("declined");
            return;
        }
        if (job || view) leave("replace");
        job=v;
        if (!draining) prepare();
    }
    function prepare() {
        if (!job) return;
        if (!current || !pageOK || Constants.hdrRendering || broken) {
            leave("refused"); return;
        }
        ++gateEpoch;
        fenced=true;
        settling=true;
        prepareTimeout.restart();
        note("fence");
        Qt.callLater(stage);
    }
    function stage() {
        if (!settling || !usable || !job || view) return;
        if (Constants.hdrRendering) { leave("owner-conflict"); return; }
        settling=false;
        view=displayFactory.createObject(lane,{control:lane,hostWindow:mainWindow,snap:job,producer:rgbSurface});
        if (!view) { leave("create-error"); return; }
        Qt.callLater(acquire);
    }
    function acquire() {
        if (!job || !view || owned || draining) return;
        if (!usable || Constants.hdrRendering || view.failed) { leave("conflict-or-error"); return; }
        if (!view.ready) return;
        prepareTimeout.stop();
        owned=true;
        Constants.hdrRendering=true;
        if (!owned || !view) return;
        if (!Constants.hdrRendering) { leave("request-refused"); return; }
        firstSwap.restart();
        lease.restart();
        mainWindow.requestUpdate();
        if (view) view.requestUpdate();
        note("request");
    }
    Component { id: displayFactory; C2Surface {} }
    function leave(reason) {
        if (!job && !view && !owned && (!fenced || draining)) return;
        note("leave-"+reason);
        settling=false;
        prepareTimeout.stop();firstSwap.stop();lease.stop();
        var mine=owned, old=view, previous=job;
        owned=false;
        view=null;
        job=null;
        if (old) { old.retired=true; old.hide(); old.destroy(); }
        else discard(previous);
        if (mine) {
            draining=true;
            restoredSwaps=0;
            if (Constants.hdrRendering) Constants.hdrRendering=false;
            if (mainWindow) mainWindow.requestUpdate();
            guardEnd.retries=0;
            guardEnd.restart();
            note("release-request");
        } else if (!draining) finish();
    }
    function finish() {
        guardEnd.stop();
        draining=false;
        fenced=false;
        Qt.callLater(reportRestore);
        if(job)Qt.callLater(prepare);
    }
    function reportRestore() { note("restored"); }
    function swapped(win) {
        if (win!==view || !showing) return;
        firstSwap.stop();
        note("first-swap");
    }
    Timer { id:prepareTimeout; interval:1800; onTriggered:lane.leave("not-ready") }
    Timer { id:firstSwap; interval:950; onTriggered:lane.leave("no-swap") }
    Timer { id:lease; interval:10000; onTriggered:lane.leave("timeout") }
    Timer {
        id:guardEnd
        interval:65
        property int retries:0
        onTriggered: {
            if (!lane.restoredSwaps && ++retries<4) {
                if(lane.mainWindow)lane.mainWindow.requestUpdate();
                restart();
            } else lane.finish();
        }
    }
    Connections {
        target:lane.rgbSurface
        function onHdrPair(snapshot) { lane.offer(snapshot); }
    }
    Connections {
        target:lane.mainWindow
        enabled:lane.draining
        function onFrameSwapped() { if(lane.draining) ++lane.restoredSwaps; }
    }
    Connections {
        target:Constants
        function onHdrRenderingChanged() {
            if(lane.owned && !Constants.hdrRendering) lane.leave("revoked");
        }
    }
    onCurrentChanged: if(job && !current) leave("timeline")
    onPageOKChanged: if(!pageOK)leave("page")
    onExclusiveChanged: {
        if (exclusive && settling) Qt.callLater(stage);
        if (!exclusive && owned) leave("not-isolated");
    }
    Component.onDestruction: {
        leave("destroy");
        fenced=false;
    }
}
