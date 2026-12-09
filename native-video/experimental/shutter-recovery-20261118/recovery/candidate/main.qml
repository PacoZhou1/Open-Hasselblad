import QtQuick
import "FileRequests.js" as FileRequests
import "ShutterCounter.js" as ShutterCounter
import "PreferenceHook.js" as PreferenceHook
import "ExposureAssistData.js" as ExposureAssistData
import "ModeTransitionGate.js" as ModeTransitionGate
import QtQuick.Window
import com.hasselblad.proxies as FocusProxy
import com.hasselblad.video
import com.hasselblad.keys

Window {
    id: root
    objectName: "MainWindow"
    color: "transparent"
    width: 1024
    height: 768
    visibility: Window.FullScreen

    QtObject {
        id: modeTransition
        property bool active: false
        property string targetMode: "photo"
        property var request: null
        property double beganAt: 0
        property double clock: Date.now()
        property bool painted: false
        readonly property bool takingLonger: active && clock-beganAt>8000
        function begin(target, commandId) {
            targetMode=target; beganAt=Date.now(); clock=beganAt; painted=false;
            request=ModeTransitionGate.begin(target,commandId,beganAt);
            active=true;
            root.uiLog("mode_transition_begin",{target:target,id:commandId});
            root.writeAfContext();
        }
        function observe(v) {
            if (!rec.fresh || !v || v.schema!==1 || v.fresh!==true) return;
            if (!active && (v.job_kind==="enter" || v.job_kind==="exit" ||
                            (v.mode==="photo" && v.photo_ready===false))) {
                begin(v.mode==="video" ? "video" : "photo",String(v.command_id || ""));
                request.acknowledged=true; // Observed backend transition, not a local request.
            }
            if (!active) return;
            var outcome=ModeTransitionGate.step(request,v,rec.fresh);
            if (outcome.ready) {
                if (outcome.target) targetMode=outcome.target;
                root.uiLog("mode_transition_ready",{target:targetMode,ms:Date.now()-beganAt,reason:outcome.reason});
                active=false; request=null; root.writeAfContext();
            }
        }
    }
    Timer { interval:250; repeat:true; running:modeTransition.active; onTriggered:modeTransition.clock=Date.now() }
    ModeTransitionOverlay {
        id:modeTransitionView
        anchors.fill:parent
        // Native connection/error and power-off dialogs remain actionable.
        active:modeTransition.active && ["error","usb_connected","battery_exhausted",
               "bt_connection_request","upgrade_finished","shutdown"].indexOf(root.stockState())<0
        targetMode:modeTransition.targetMode
        takingLonger:modeTransition.takingLonger
        onCancelRequested:recorder.setVideoMode(false)
    }
    Connections {
        target:root
        enabled:modeTransitionView.visible && !modeTransition.painted
        function onFrameSwapped() {
            modeTransition.painted=true;
            root.uiLog("mode_transition_painted",{target:modeTransition.targetMode,ms:Date.now()-modeTransition.beganAt});
        }
    }

    // The owned native service absorbs still capture and publishes one full-press edge.
    // Qt receives no separate recording action, so one body press cannot toggle twice.
    property bool nativeShutter: false
    readonly property int videoShutterOverride:
        recorder.videoMode && rec.session === "up" && !nativeShutter && !drive.driveVisible ? 3 : 0
    function pollNativeShutter() {
        FileRequests.read("native-shutter", "file:///tmp/x2v-live/fullpress", function(status, text) {
            var on = String(text || "").trim() === "1";
            if (on !== root.nativeShutter) { root.nativeShutter = on; uiLog("native_shutter", {on: on}); }
            });
    }
    // The session's viewfinder (/tmp/x2v-live/view): "isp" puts the ISP's own picture on the display
    // plane under this window, which then must leave it uncovered; "raw" is residentPreview's.
    property bool ispView: false
    function pollView() {
        FileRequests.read("view-source", "file:///tmp/x2v-live/view", function(status, text) {
            var on = String(text || "").trim() === "isp";
            if (on !== root.ispView) { root.ispView = on; uiLog("isp_view", {on: on}); }
            });
    }
    Timer { interval: 400; repeat: true; running: recorder.videoMode; triggeredOnStart: true; onTriggered: { root.pollNativeShutter(); root.pollView(); } }


    function shutterTrigger(source, detail) {
        var allowed = source === "forwarded" && nativeShutter && rec.backendReady &&
                      rec.session === "up" && recorder.videoMode && shutterCounterReady;
        var accepted = allowed && bodyKeys.recordToggle();
        uiLog("shutter", {source: source, accepted: !!accepted, phase: rec.phase,
                          stock: root.stockState(), detail: detail});
        return !!accepted;
    }
    property int keysLogged: 0
    function logKey(where, event) {
        if (keysLogged >= 120) return;
        keysLogged++;
        uiLog("key", {where: where, key: event.key, repeat: event.isAutoRepeat});
    }
    function handleVideoFullPress(event, released) {
        if (!event) return false;
        if (!released) logKey("viewfinder", event);
        if (!recorder.videoMode || !bodyKeys.isFullPressEvent(event)) return false;
        // The native counter is authoritative, including on a long-held press.
        bodyKeys.semanticShutterInput("full_press", released);
        event.accepted = true;
        return true;
    }
    function handleVideoZoom(event, released) {
        if (!event || released || event.isAutoRepeat || !recorder.videoMode || rec.session !== "up")
            return false;
        if (videoGallery.visible || root.settingsOpen) return false;
        if (!bodyKeys.isZoomEvent(event)) return false;
        root.toggleFocusMagnify();
        event.accepted = true;
        return true;
    }
    property var shutterCounter: ShutterCounter.create()
    property bool shutterCounterReady: false
    property int shutterEpoch: 0
    function resetShutterCounter() {
        root.cancelShutterSequence("source");
        shutterEpoch++;
        ShutterCounter.reset(shutterCounter, publishedSourcePid);
        shutterCounterReady = false;
    }
    function pollShutter() {
        var askedPid = publishedSourcePid, askedEpoch = shutterEpoch;
        if (askedPid <= 0) return;
        FileRequests.read("forwarded-shutter", "file:///tmp/x2v-live/shutter", function(status, text) {
            if (askedPid !== root.publishedSourcePid || askedEpoch !== root.shutterEpoch) return;
            var result = ShutterCounter.observe(root.shutterCounter, askedPid, status, text);
            root.shutterCounterReady = root.shutterCounter.ready;
            if (result.press) root.queueShutterEdges(result.edges, askedPid, askedEpoch);
        });
    }
    // Each physical edge is consumed only after the preceding start/stop has
    // reached its real backend phase. Bounded count, no repeated toggles in one
    // event turn and no replay across a source epoch or explicit cancellation.
    property int shutterQueuedEdges: 0
    property int shutterQueuePid: 0
    property int shutterQueueEpoch: 0
    property string shutterAwait: ""
    property double shutterActionDeadline: 0
    property bool shutterSequenceDispatch: false
    function cancelShutterSequence(reason) {
        var waitingExposure = shutterAwait === "start" && root.pendingRecordAfterExposure !== null;
        shutterQueuedEdges = 0; shutterAwait = ""; shutterActionDeadline = 0;
        shutterQueuePid = 0; shutterQueueEpoch = 0;
        if (waitingExposure) root.cancelPendingExposureRecord("shutter_" + reason);
    }
    function queueShutterEdges(edges, pid, epoch) {
        if (!Number.isInteger(edges) || edges <= 0 || pid !== publishedSourcePid || epoch !== shutterEpoch)
            return false;
        if (shutterQueuedEdges + edges > 32) {
            root.cancelShutterSequence("overflow");
            recorder.stop();
            root.uiLog("shutter_queue_cancelled", {reason:"overflow"});
            return false;
        }
        shutterQueuePid = pid; shutterQueueEpoch = epoch;
        shutterQueuedEdges += edges;
        root.drainShutterEdges();
        return true;
    }
    function drainShutterEdges() {
        if (!shutterQueuedEdges && !shutterAwait) return;
        if (shutterQueuePid !== publishedSourcePid || shutterQueueEpoch !== shutterEpoch ||
                !recorder.videoMode || rec.session !== "up" || !rec.backendReady || modeTransition.active) {
            root.cancelShutterSequence("context"); return;
        }
        if (shutterAwait) {
            if (Date.now() >= shutterActionDeadline) {
                root.cancelShutterSequence("timeout"); recorder.stop();
                root.uiLog("shutter_queue_cancelled", {reason:"timeout"}); return;
            }
            if (shutterAwait === "start") {
                if (rec.phase === "recording") shutterAwait = "";
                else if (["idle","saved","error"].indexOf(rec.phase) >= 0 &&
                         !bodyKeys.startCommandPending && !root.pendingRecordAfterExposure) {
                    root.cancelShutterSequence("start_cancelled"); return;
                } else return;
            } else {
                if (rec.phase === "error") { root.cancelShutterSequence("stop_error"); return; }
                if (["idle","saved"].indexOf(rec.phase) >= 0) shutterAwait = "";
                else return;
            }
        }
        if (!shutterQueuedEdges) return;
        var stopping = rec.phase === "recording" || recorder.stopNeedsRetry === true;
        shutterQueuedEdges--;
        shutterSequenceDispatch = true;
        var accepted = root.shutterTrigger("forwarded", {queued: true, remaining:shutterQueuedEdges});
        shutterSequenceDispatch = false;
        if (!accepted) { root.cancelShutterSequence("rejected"); return; }
        shutterAwait = stopping ? "stop" : "start";
        shutterActionDeadline = Date.now() + (stopping ? 45000 : 12000);
    }
    Timer { interval: 30; repeat: true; running: rec.session === "up"; onTriggered: { root.pollShutter(); root.drainShutterEdges(); } }

    Loader {
        id: liveviewLoader
        objectName: "liveview_loader"
        width: 1024
        height: 768
        scale: root.width / 1024
        anchors.centerIn: parent
        visible: startLiveviewAtStart
        active: true
        focus: startLiveviewAtStart
        asynchronous: true
        readonly property int keyOverride: root.videoShutterOverride
        source: "X2VLiveViewImage.qml"
        onLoaded: {
            item.videoMenuRequested.connect(root.beginVideoMenu);
            item.touchTracking.trialEnabled=Qt.binding(function() { return root.votState.enabled===true && root.arbitraryIntentHookReady; });
            item.touchTracking.videoMode=Qt.binding(function() { return recorder.videoMode && rec.session==="up"; });
            // 17f sessions for these profiles install the matching shared ML
            // child guard; do not apply this policy to other video sources.
            item.touchTracking.sharedMl=Qt.binding(function() {
                return rec.backendReady && rec.session==="up" && root.publishedSourcePid>0 &&
                    (rec.profileId==="raw_3920_2946_24" || rec.profileId==="raw_3920_2946_25" || rec.profileId==="raw_3920_2946_30");
            });
            // Use the published intent: Date.now() inside a binding does not
            // invalidate it when the short navigation hold expires.
            item.touchTracking.navigationContext=Qt.binding(function() {
                return root.lastAfContext==="viewfinder" || root.lastAfContext.indexOf("tracking:")===0 ? "viewfinder" : "navigation";
            });
            item.touchTracking.expectedSourcePid=Qt.binding(function() { return root.publishedSourcePid; });
            item.touchTracking.rawFrameCount=Qt.binding(function() { return root.publishedRawFrames; });
            item.touchTracking.nativeState=Qt.binding(function() { return root.votState; });
            item.touchTracking.quietToken=Qt.binding(function() { return root.votQuietToken; });
            item.touchTracking.ownerChanged.connect(root.writeAfContext);
            item.touchTracking.controlEvent.connect(function(action,detail) {
                root.uiLog("vot_"+action,detail);
                if (action==="tap_received" && root.votAutoDiagnosticCapture) root.startVotDiagnostics();
                if (action==="roi_applied") root.votPendingFrame=detail;
                if (action==="recovery_required") { root.votRecoveryHold=true;root.writeAfContext(); }
            });
            item.videoAfNavigation = Qt.binding(function() { return recorder.videoMode && rec.session === "up" && root.nativeShutter; });
            mainContentLoader.setSource("X2VMainContent.qml", {liveviewLoader: liveviewLoader,
                videoHandoffControlled:Qt.binding(function() { return modeTransition.active; })});
        }
        Keys.onPressed: (event) => { root.handleVideoZoom(event, false) || root.handleVideoFullPress(event, false); }
        Keys.onReleased: (event) => { root.handleVideoZoom(event, true); root.handleVideoFullPress(event, true); }
    }
    // Resident session viewfinder: the stock liveview has no frames while group 13 owns the sensor.
    // Two images take turns: while one is shown the other loads the newest frame, and the next
    // load starts as soon as that one lands, at most every PACE ms. preview.gen is read beside
    // the loads, not before each one (that held it to 12 fps), and only a number not loaded yet
    // starts a load: a frame decoded twice cost this process CPU the recorders then lacked.
    // Under the stock liveview, which draws no picture of its own (that is a display plane) but
    // carries LiveViewOverlay: the ISO / WB / shutter / aperture readouts the body keys change.
    // In ISP view the display plane has the picture, and this would only cover it.
    Item {
        id: residentPreview
        objectName: "x2vResidentPreview"
        z: -1
        anchors.fill: parent
        visible: rec.session === "up" && !videoGallery.visible && (!root.ispView || root.focusMagnify)
        readonly property int pace: 38
        property int front: 0
        property int seq: 0
        property int shown: 0
        property double lastLoad: 0
        property string genWritten: ""
        property string genLoaded: ""
        property bool asking: false
        function pollGen() {
            if (asking) return;
            asking = true;
            var started = FileRequests.read("preview-generation", "file:///tmp/x2v-live/preview.gen", function(status, text) {
                residentPreview.asking = false;
                var g = String(text || "").trim();
                if (g && g !== residentPreview.genWritten) { residentPreview.genWritten = g; residentPreview.next(); }
            });
            if (!started) residentPreview.asking = false;
        }
        function next() {
            var back = front ? pvA : pvB;
            if (!visible || back.status === Image.Loading || !genWritten || genWritten === genLoaded) return;
            var wait = pace - (Date.now() - lastLoad);
            if (wait > 0) { paceTimer.interval = Math.ceil(wait); paceTimer.restart(); return; }
            lastLoad = Date.now();
            genLoaded = genWritten;
            back.source = "file:///tmp/x2v-live/preview.ppm?" + (++seq);
        }
        function landed(img) {
            if (img.status === Image.Loading) return;
            if (img === (front ? pvA : pvB) && img.status === Image.Ready) { front = img === pvB ? 1 : 0; shown++; }
            next();
        }
        onVisibleChanged: { if (visible) next(); else { pvA.source = ""; pvB.source = ""; genLoaded = ""; } }
        Image {
            id: pvA
            anchors.fill: parent
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            cache: false
            visible: residentPreview.front === 0
            onStatusChanged: residentPreview.landed(pvA)
        }
        Image {
            id: pvB
            anchors.fill: parent
            fillMode: Image.PreserveAspectFit
            asynchronous: true
            cache: false
            visible: residentPreview.front === 1
            onStatusChanged: residentPreview.landed(pvB)
        }
        Timer { id: paceTimer; repeat: false; onTriggered: residentPreview.next() }
        Timer { interval: 25; repeat: true; running: residentPreview.visible; onTriggered: residentPreview.pollGen() }
    }
    Rectangle {
        z: -1
        anchors.fill: parent
        color: "black"
        visible: recorder.videoMode && rec.session !== "up" && !videoGallery.visible
    }
    Loader {
        id: mainContentLoader
        objectName: "mainContentLoader"
        width: 1024
        height: 768
        scale: root.width / 1024
        anchors.centerIn: parent
        visible: true
        active: true
        focus: !liveviewLoader.focus
        asynchronous: true
        readonly property int keyOverride: root.videoShutterOverride
        onLoaded: {
            item.videoHandoffLiveViewSuppressed.connect(function(requested,count) {
                root.uiLog("mode_liveview_gui_suppressed",{enabled:requested,count:count});
            });
            root.installKeyHook();
            root.uiLog("stock_root_loaded", {status: status});
        }
    }

    function mainModel() {
        if (!mainContentLoader.item) return null;
        var data = mainContentLoader.item.data;
        for (var i = 0; i < Math.min(data.length, 128); ++i) {
            var item = data[i];
            if (item && typeof item.toggle_screen === "function" && item.browseView !== undefined && item.controlScreen !== undefined)
                return item;
        }
        return null;
    }

    RecordingProfiles {
        id: profileSelection
        selectedProfileId: "raw_3920_2946_24"
        backendProfileId: rec.backendReady ? rec.profileId : ""
        backendReady: rec.backendReady
        busy: rec.busy || root.pendingRecordAfterExposure !== null || bodyKeys.startCommandPending
        onIntentSelected: (id) => root.requestProfile(id)
        onDurationSelected: (seconds) => root.writeCmd("duration_" + seconds)
    }
    // The supervisor owns the codec; a choice shows at once and then follows what it publishes.
    property double profileAskedAt: 0
    function requestProfile(id) {
        var p = profileSelection.find(id);
        if (!p) return;
        root.cancelShutterSequence("profile");
        root.cancelPendingExposureRecord("profile");
        profileAskedAt = Date.now();
        root.writeCmd("profile_" + p.id);
    }

    QtObject {
        id: rec
        property bool backendReady: false
        property bool fresh: false
        property string phase: "idle"
        property string detail: ""
        property int uptime: 0
        property string profileId: ""
        property string mode: "photo"
        property string session: "down"
        property real seconds: 0
        property int frames: 0
        property double seenAt: 0
        readonly property bool busy: modeTransition.active || ["entering", "exiting", "starting", "recording", "finalizing"].indexOf(phase) >= 0
        function apply(v) {
            if (!v || v.schema !== 1) return;
            if (typeof v.uptime === "number" && v.uptime !== uptime) { uptime = v.uptime; seenAt = Date.now(); }
            // The supervisor rewrites this file several times a second; an unchanged clock means it is gone.
            fresh = v.fresh === true && Date.now() - seenAt < 3000;
            profileId = typeof v.profile_id === "string" && profileSelection.find(v.profile_id) ? v.profile_id : "";
            backendReady = fresh && v.backend_ready === true && !!profileId;
            root.publishedSourcePid = backendReady && Number.isInteger(v.source_pid) && v.source_pid>0 ? v.source_pid : 0;
            root.publishedRawFrames = backendReady && Number.isFinite(v.raw_total) ? v.raw_total : 0;
            if (profileId && profileId !== profileSelection.selectedProfileId && Date.now() - root.profileAskedAt > 3000)
                profileSelection.selectedProfileId = profileId;
            if (typeof v.phase === "string") phase = v.phase;
            detail = typeof v.detail === "string" ? v.detail : "";
            if (v.mode === "video" || v.mode === "photo") mode = v.mode;
            if (typeof v.session === "string") session = v.session;
            seconds = typeof v.seconds === "number" ? v.seconds : 0;
            frames = typeof v.frames === "number" ? v.frames : 0;
            if (typeof v.duration_limit_seconds === "number") profileSelection.durationSeconds = v.duration_limit_seconds;
            modeTransition.observe(v);
        }
    }

    QtObject {
        id: recorder
        property bool available: true
        property bool fresh: rec.fresh
        readonly property bool videoMode: rec.mode === "video"
        property string phase: rec.phase
        property int frames: rec.phase === "recording" ? Math.max(1, rec.frames) : 0
        property int durationTicks: rec.phase === "recording" ? Math.round(shownSeconds * 90000) : 0
        // The clip's seconds arrive four times a second and late by a varying amount; shown as
        // they come, the clock now and then skipped a second. It runs on from the last value
        // at this side's own pace, and never backwards.
        property real shownSeconds: 0
        property real anchorSeconds: 0
        property double anchorAt: 0
        function tick() {
            if (rec.phase !== "recording") { shownSeconds = 0; anchorAt = 0; return; }
            var now = Date.now();
            if (!anchorAt || rec.seconds !== anchorSeconds) { anchorSeconds = rec.seconds; anchorAt = now; }
            shownSeconds = Math.max(shownSeconds, anchorSeconds + Math.min(1.0, (now - anchorAt) / 1000));
        }
        property bool rtpConfirmedOff: rec.phase === "saved" || rec.phase === "idle"
        property bool stopNeedsRetry: false
        property string previewError: ""
        readonly property string formatLabel: profileSelection.selected.format + " " + profileSelection.selected.width + "×" + profileSelection.selected.height
        function setVideoMode(value) {
            if (!value) { root.cancelShutterSequence("mode"); root.cancelPendingExposureRecord("mode"); }
            var id=root.writeCmd(value ? "video_on" : "video_off");
            modeTransition.begin(value ? "video" : "photo",id);
        }
        function start() { return root.requestRecordingStart(); }
        function stop() {
            if (!root.shutterSequenceDispatch) root.cancelShutterSequence("stop");
            var waiting = root.pendingRecordAfterExposure !== null;
            root.cancelPendingExposureRecord("stop");
            if (!waiting) root.writeCmd("stop");
            return true;
        }
        function refreshCatalog() { root.loadCatalog(); }
    }

    PlaybackSession {
        id: playbackController
        available: true
        fresh: true
        approvedRoots: [
            "/blackbox/x2v-native-20261011",
            "/mnt/media_rw/ssd/X2V_VIDEO",
            "/mnt/media_rw/ssd/X2V_RAW"
        ]
        Component.onCompleted: root.loadCatalog()
        onRefreshRequested: root.loadCatalog()
    }

    function fallbackCatalog() { return {schemaVersion: 1, clips: []}; }
    function playableClips(v) {
        var out = [], ids = {};
        if (!v || v.schemaVersion !== 1 || !v.clips) return out;
        for (var i = 0; i < v.clips.length; i++) {
            var c = v.clips[i];
            if (!c || typeof c.source !== "string" || !/\.(mov|mp4)$/i.test(c.source)) continue;
            if (typeof c.id !== "string" || !c.id || ids[c.id]) continue;
            ids[c.id] = true;
            out.push(c);
        }
        return out;
    }
    function loadCatalog() {
        FileRequests.read("video-catalog", "file:///blackbox/x2v-native-20261011/rec/catalog.json", function(status, text) {
            var snap = root.fallbackCatalog();
            try {
                var v = JSON.parse(text);
                var clips = root.playableClips(v);
                if (clips.length) snap = {schemaVersion: 1, clips: clips};
            } catch (e) {}
            playbackController.replaceCatalog(snap);
            });
    }
    property int cmdCount: 0
    property var pendingRecordAfterExposure: null
    property int recordIntentEpoch: 0
    function cancelPendingExposureRecord(reason) {
        recordIntentEpoch++;
        if (root.pendingRecordAfterExposure === null) return;
        root.pendingRecordAfterExposure = null;
        bodyKeys.cancelPendingStart();
        root.uiLog("record_exposure_cancelled", {result: reason});
    }
    function requestRecordingStart() {
        if (!recorder.videoMode || !rec.backendReady || modeTransition.active || root.publishedSourcePid <= 0 ||
                profileSelection.selectedProfileId !== rec.profileId)
            return false;
        var vm = liveviewLoader.item ? liveviewLoader.item.viewModel : null;
        if (vm && vm.videoExposureChangePending) {
            root.pendingRecordAfterExposure = {pid: root.publishedSourcePid,
                profile: rec.profileId, epoch: root.recordIntentEpoch};
            root.uiLog("record_wait_exposure", {pid: root.publishedSourcePid});
            return true;
        }
        root.pendingRecordAfterExposure = null;
        root.writeCmd("start");
        return true;
    }
    function finishExposureRecord(result) {
        var pending = root.pendingRecordAfterExposure;
        root.pendingRecordAfterExposure = null;
        if (!pending) return;
        if (result === "done" && pending.pid === root.publishedSourcePid &&
                pending.epoch === root.recordIntentEpoch && pending.profile === rec.profileId &&
                pending.profile === profileSelection.selectedProfileId &&
                recorder.videoMode && rec.backendReady && !modeTransition.active &&
                ["idle", "saved", "error"].indexOf(rec.phase) >= 0) {
            root.writeCmd("start");
        } else {
            bodyKeys.cancelPendingStart();
            root.uiLog("record_exposure_cancelled", {result: result});
        }
    }
    function writeCmd(name) {
        var id = Date.now() + "-" + (++cmdCount);
        console.info("X2V_PRR_GUI " + JSON.stringify({event: "command", name: name, id: id}));
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///tmp/x2v-product/gui.cmd");
        xhr.send(id + " " + name + "\n");
        return id;
    }
    function pollRec() {
        FileRequests.read("rec-state", "file:///tmp/x2v-product/state.json", function(status, text) {
            try { rec.apply(JSON.parse(text)); } catch (e) {}
            });
    }

    DriveAttach {
        id: drive
        stockRoot: mainContentLoader.item
        recorder: recorder
        recordingProfiles: profileSelection
        controlScreenModel: root.mainModel() ? root.mainModel().controlScreen : null
    }

    Loader {
        id: experimentalUiLoader
        objectName: "x2vExperimentalUiLoader"
        anchors.fill: parent
        z: 100002
        active: mainContentLoader.status === Loader.Ready && !!mainContentLoader.item
        sourceComponent: Component {
            ExperimentalVideoUi {
                stockRoot: mainContentLoader.item
                liveviewRoot: liveviewLoader.item
                recordingProfiles: profileSelection
                gyroExportEnabled: root.gyroExportEnabled
                onGyroExportRequested: (enabled) => root.setGyroExportPreference(enabled)
                videoIbisEnabled: root.videoIbisEnabled
                onVideoIbisRequested: (enabled) => root.setVideoIbisPreference(enabled)
                histogramEnabled: root.rawHistogramEnabled
                onHistogramRequested: (enabled) => root.setHistogramPreference(enabled)
                nativeExposureModel: root.mainModel() ? root.mainModel().controlScreen : null
                videoMode: recorder.videoMode
                galleryOpen: videoGallery.visible
                interactionAllowed: !videoGallery.visible
            }
        }
    }

    readonly property bool settingsOpen: experimentalUiLoader.item && experimentalUiLoader.item.experimentalOpen

    BodyKeys {
        id: bodyKeys
        recorder: recorder
        recordingProfiles: profileSelection
        hardwareShutterReady: rec.backendReady && root.nativeShutter && root.shutterCounterReady
        viewfinderReady: rec.session === "up" && root.stockState() === "liveview" &&
                         !modeTransition.active && !root.videoMenuPending && !root.isoWbShown
        galleryOpen: videoGallery.visible
        settingsOpen: root.settingsOpen
        driveVisible: drive.driveVisible
        stockFocus: liveviewLoader.item
        stockRoot: mainContentLoader.item
        onPlayRequested: root.handlePlay()
    }

    function handlePlay() {
        if (recorder.phase === "recording" || recorder.phase === "finalizing") return false;
        if (videoGallery.visible) {
            if (playbackController.active) playbackController.stop();
            else {
                playbackController.stop();
                videoGallery.visible = false;
            }
            return true;
        }
        return root.openGallery();
    }
    function leavePlayback() {
        playbackController.stop();
        videoGallery.visible = false;
        root.focusMagnify = false;
        root.restoreStockFocus();
        root.uiLog("playback_leave", {reason: "half_press"});
        return true;
    }
    function nativeShutterInput(action, released) { return bodyKeys.semanticShutterInput(action, released); }
    property var arbitraryHookStock: null
    property var arbitraryHookItem: null
    property bool arbitraryIntentHookReady: false
    property int standaloneIntentSeq: 0
    property string standaloneIntentBody: ""
    property bool standaloneIntentWriting: false
    function pumpStandaloneIntent() {
        if (!standaloneIntentBody || standaloneIntentWriting) return;
        var body=standaloneIntentBody;
        standaloneIntentWriting=true;
        var started=FileRequests.write("vot-pref-standalone", "file:///tmp/x2v-live/vot-pref-request", body, function(status,text) {
            root.standaloneIntentWriting=false;
            if (root.standaloneIntentBody===body && (status===0 || status===200)) root.standaloneIntentBody="";
        });
        if (!started) standaloneIntentWriting=false;
    }
    Timer { interval:100;repeat:true;running:root.standaloneIntentBody!=="";onTriggered:root.pumpStandaloneIntent() }
    function installArbitraryIntentHook() {
        var stock=mainContentLoader.item;
        if (!stock || !stock.data) { arbitraryIntentHookReady=false;return; }
        if (stock===arbitraryHookStock && arbitraryHookItem) return;
        arbitraryIntentHookReady=false;
        var target=PreferenceHook.find(stock);
        if (!target) return;
        target.setArbitraryTracking.connect(function(value) {
            if (!recorder.videoMode) return;
            var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
            if (tracker) tracker.userArbitraryIntent(value===true);
            else {
                root.standaloneIntentBody=String(Date.now())+"-"+(++root.standaloneIntentSeq)+" intent "+(value===true?"true":"false")+"\n";
                root.pumpStandaloneIntent();
            }
        });
        arbitraryHookStock=stock;arbitraryHookItem=target;arbitraryIntentHookReady=true;
        root.uiLog("vot_preference_hook",{installed:true});
    }
    property var browseHookItem: null
    property string lastStockState: ""
    function installBrowseHook() {
        var stock = mainContentLoader.item;
        if (!stock || stock === browseHookItem || !stock.data) return;
        var vm = null;
        var sm = null;
        var n = Math.min(stock.data.length, 128);
        for (var i = 0; i < n; ++i) {
            var item = stock.data[i];
            if (!item || typeof item.toggle_screen !== "function") continue;
            if (item.browseView !== undefined && item.controlScreen !== undefined) vm = item;
            else if (item.blockKeys !== undefined) sm = item;
        }
        if (!vm || !sm) return;
        // The keys a stock screen does not take itself reach MainContent.keyPressed, which emits
        // this first (auto-repeats excluded): the full press from the control screen or ISO pages.
        if (sm.keyPressed) sm.keyPressed.connect(function (k) {
            if (recorder.videoMode && bodyKeys.isFullPressKey(k))
                root.shutterTrigger("stock_key", {key: k});
        });
        // toggle_screen is a signal. Assigning a function does not disconnect
        // the stock state machine, so Playback still opens the photo browser.
        try { vm.toggle_screen.disconnect(sm.toggle_screen); }
        catch (e) {
            browseHookItem = stock;
            root.uiLog("browse_hook", {installed: false, error: String(e)});
            return;
        }
        browseHookItem = stock;
        vm.toggle_screen.connect(function (name, arg) {
            root.uiLog("toggle_screen", {name: name, video: recorder.videoMode});
            // In photo mode Playback stays the stock photo browser.
            if (name === "browse_view" && recorder.videoMode) {
                root.handlePlay();
                return;
            }
            sm.toggle_screen(name, arg);
        });
        root.uiLog("browse_hook", {installed: true});
    }
    property var keyHookItem: null
    property bool keyHooked: false
    function installKeyHook() {
        var stock = mainContentLoader.item;
        if (!stock || stock === keyHookItem || typeof stock.keyPressed !== "function") return;
        // Once per stock item: where keyPressed is a declared QML function it is read-only,
        // and every retry from the timer below only threw again.
        keyHookItem = stock;
        keyHooked = false;
        var origPressed = stock.keyPressed;
        var origReleased = stock.keyReleased;
        try {
            hookKeys(stock, origPressed, origReleased);
            keyHooked = true;
        } catch (e) {
            root.uiLog("key_hook", {installed: false, error: String(e)});
        }
    }
    function hookKeys(stock, origPressed, origReleased) {
        stock.keyPressed = function (event) {
            if (bodyKeys.isPlayEvent(event)) {
                root.handlePlay();
                event.accepted = true;
                return;
            }
            if (root.handleVideoZoom(event, false)) return;
            if (recorder.videoMode && bodyKeys.isFullPressEvent(event)) {
                root.shutterTrigger("stock_hook", {key: event.key});
                event.accepted = true;
                return;
            }
            origPressed(event);
        };
        if (typeof origReleased === "function") {
            stock.keyReleased = function (event) {
                if (recorder.videoMode && bodyKeys.isFullPressEvent(event)) {
                    event.accepted = true;
                    return;
                }
                origReleased(event);
            };
        }
    }

    PrrFrameSurface {
        id: rgbSurface
        width: 0
        height: 0
        visible: false
        session: playbackController
        playerBase: "http://127.0.0.1:18763"
        operational: true
    }
    VideoGallery {
        id: videoGallery
        z: 100010
        anchors.fill: parent
        visible: false
        session: playbackController
        playbackSurface: Component {
            Item {
                anchors.fill: parent
                // ProRes RAW frames: decoded off the GUI thread into the hidden one of two images,
                // which is shown once it is ready, as the resident preview does.
                Item {
                    id: prrFrames
                    anchors.fill: parent
                    visible: rgbSurface.activeSource !== ""
                    property int front: 0
                    readonly property string want: rgbSurface.frameUrl
                    onWantChanged: next()
                    function next() {
                        if (!want) { prrA.source = ""; prrB.source = ""; return; }
                        var shown = front ? prrB : prrA, back = front ? prrA : prrB;
                        if (back.status === Image.Loading || String(shown.source) === want || String(back.source) === want) return;
                        back.source = want;
                    }
                    function landed(img) {
                        if (img.status === Image.Loading) return;
                        if (img === (front ? prrA : prrB) && img.status === Image.Ready) front = img === prrB ? 1 : 0;
                        next();
                    }
                    Image {
                        id: prrA
                        anchors.fill: parent
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        cache: false
                        visible: prrFrames.front === 0
                        onStatusChanged: prrFrames.landed(prrA)
                    }
                    Image {
                        id: prrB
                        anchors.fill: parent
                        fillMode: Image.PreserveAspectFit
                        asynchronous: true
                        cache: false
                        visible: prrFrames.front === 1
                        onStatusChanged: prrFrames.landed(prrB)
                    }
                }
                // H.264 clips: the stock hardware-decoding player, as FirstTimeGuide uses it.
                VideoItemSessionAdapter {
                    anchors.fill: parent
                    session: playbackController
                    accept: "\\.mp4$"
                    videoItemComponent: Component { VideoItem {} }
                    playingStatus: VideoItem.Playing; doneStatus: VideoItem.Done; errorStatus: VideoItem.Error
                    operational: true
                }
            }
        }
        onLeaveRequested: root.leavePlayback()
        // With the focus here the stock root never sees Playback; it closes what it opened.
        Keys.onPressed: (event) => {
            root.uiLog("gallery_key", {key: event.key});
            if (bodyKeys.isPlayEvent(event)) { root.handlePlay(); event.accepted = true; }
            else if (bodyKeys.isHalfPressEvent(event)) { root.leavePlayback(); event.accepted = true; }
        }
    }

    function openGallery() {
        if (recorder.phase === "recording" || recorder.phase === "finalizing") return false;
        root.writeCmd("catalog_refresh");
        root.loadCatalog();
        videoGallery.visible = true;
        videoGallery.forceActiveFocus();
        return true;
    }
    function playClip() {
        videoGallery.visible = true;
        if (playbackController.clips.length) playbackController.open(playbackController.clips[0].id);
    }

    Text {
        id: noticeText
        z: 100020
        anchors.horizontalCenter: parent.horizontalCenter
        anchors.top: parent.top
        anchors.topMargin: 66
        readonly property string phaseText: rec.phase === "entering" ? "正在进入视频模式…" :
                                            rec.phase === "exiting" ? "正在返回拍照…" : ""
        visible: !modeTransition.active && (rec.detail !== "" || phaseText !== "") && !videoGallery.visible && !root.settingsOpen
        text: rec.detail !== "" ? rec.detail : phaseText
        color: "#F3B581"
        font.pixelSize: 22
    }

    // The stock ISO / WB lists run down the right edge over the viewfinder: the record button,
    // there too, steps aside while one is open. Found by name once its loader has made it.
    property var isoWbRoot: null
    property var isoWbLists: []
    property int isoWbSearch: 0
    function findNamed(item, name, depth) {
        if (!item || depth > 14) return null;
        if (item.objectName === name) return item;
        var ch = item.children || [];
        for (var i = 0; i < ch.length; i++) {
            var r = findNamed(ch[i], name, depth + 1);
            if (r) return r;
        }
        return null;
    }
    function isoWbOpen() {
        // The whole stock tree is walked at most every 2 s until the selector exists.
        if (!isoWbRoot && liveviewLoader.item && (isoWbSearch++ % 10) === 0) {
            isoWbRoot = findNamed(liveviewLoader.item, "IsoWBSelector_root", 0);
            if (isoWbRoot) {
                var names = ["IsoWbSelector_iso", "IsoWbSelector_wb", "IsoWbSelector_manualWb"], found = [];
                for (var n = 0; n < names.length; n++) { var l = findNamed(isoWbRoot, names[n], 0); if (l) found.push(l); }
                isoWbLists = found;
            }
        }
        if (!isoWbRoot || !isoWbRoot.visible) return false;
        for (var i = 0; i < isoWbLists.length; i++) if (isoWbLists[i].visible) return true;
        return false;
    }
    property bool isoWbShown: false
    Timer { interval: 200; repeat: true; running: recorder.videoMode && rec.session === "up"; onTriggered: root.isoWbShown = root.isoWbOpen() }

    // Recording uses the body shutter. Keep the image clear of a floating record control.

    property bool gyroExportEnabled: false
    function readGyroExportPreference() {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", "file:///blackbox/x2v-native-20261011/product/gyro-export.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.gyroExportEnabled = String(xhr.responseText || "").trim() === "1"; };
        xhr.send();
    }
    function setGyroExportPreference(enabled) {
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///blackbox/x2v-native-20261011/product/gyro-export.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.readGyroExportPreference(); };
        xhr.send(enabled ? "1\n" : "0\n");
    }
    property bool videoIbisEnabled: false
    function readVideoIbisPreference() {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", "file:///blackbox/x2v-native-20261011/product/video-ibis.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.videoIbisEnabled = String(xhr.responseText || "").trim() === "1"; };
        xhr.send();
    }
    function setVideoIbisPreference(enabled) {
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///blackbox/x2v-native-20261011/product/video-ibis.enabled");
        xhr.onreadystatechange = function() { if (xhr.readyState === 4) root.readVideoIbisPreference(); };
        xhr.send(enabled ? "1\n" : "0\n");
    }
    property bool rawHistogramEnabled: false
    property var rawExposureFrame: null
    property double rawExposureNow: Date.now()
    property var rawExposureDisplayCache: ({})
    property string rawExposureDisplayKey: ""
    property var rawExposureHistogram: []
    property int rawExposureGeneration: 0
    function resetRawExposure() {
        root.rawExposureGeneration++;
        root.rawExposureFrame=null;
        root.rawExposureDisplayCache=({});
        root.rawExposureDisplayKey="";
        root.rawExposureHistogram=[];
    }
    function acceptRawExposureFrame(raw, askedPid, askedGeneration) {
        if (askedGeneration !== root.rawExposureGeneration || askedPid <= 0 ||
            askedPid !== root.publishedSourcePid || !root.rawHistogramEnabled ||
            !recorder.videoMode || rec.session !== "up") return;
        if (raw && raw.pid !== askedPid) return;
        if (raw && root.rawExposureFrame && raw.pid === root.rawExposureFrame.pid &&
            (raw.sequence < root.rawExposureFrame.sequence || raw.source_ts_us < root.rawExposureFrame.source_ts_us)) return;
        root.rawExposureFrame=raw;
        var key=raw ? String(raw.pid)+":"+String(raw.sequence)+":"+String(raw.source_ts_us)+":"+String(raw.epoch_ms) : "";
        if (key !== root.rawExposureDisplayKey) {
            root.rawExposureDisplayKey=key;
            root.rawExposureHistogram=ExposureAssistData.decode(raw, root.rawExposureNow, root.rawExposureDisplayCache).histogram;
        }
    }
    onRawHistogramEnabledChanged: if (!rawHistogramEnabled) root.resetRawExposure()
    readonly property var rawExposureStatus: ExposureAssistData.decode(rawExposureFrame, rawExposureNow, rawExposureDisplayCache)
    readonly property var exposureLiveModel: liveviewLoader.item ? liveviewLoader.item.viewModel : null
    property var nativeHistogramLoader: null
    function readHistogramPreference() {
        var xhr = new XMLHttpRequest();
        xhr.open("GET", "file:///blackbox/x2v-native-20261011/product/raw-histogram.enabled");
        xhr.onreadystatechange = function () {
            if (xhr.readyState === 4) root.rawHistogramEnabled = String(xhr.responseText || "").trim() === "1";
        };
        xhr.send();
    }
    function setHistogramPreference(enabled) {
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///blackbox/x2v-native-20261011/product/raw-histogram.enabled");
        xhr.onreadystatechange = function () { if (xhr.readyState === 4) root.readHistogramPreference(); };
        xhr.send(enabled ? "1\n" : "0\n");
    }
    Timer {
        interval: 250; repeat: true; triggeredOnStart: true
        running: root.rawHistogramEnabled && recorder.videoMode && rec.session === "up"
        onTriggered: {
            root.rawExposureNow = Date.now();
            var askedPid=root.publishedSourcePid, askedGeneration=root.rawExposureGeneration;
            FileRequests.read("raw-exposure", "file:///tmp/x2v-live/exposure-raw.json", function(status, text) {
                try { root.acceptRawExposureFrame(JSON.parse(text), askedPid, askedGeneration); }
                catch (error) { root.acceptRawExposureFrame(null, askedPid, askedGeneration); }
            });
        }
    }
    Timer {
        interval: 700; repeat: true; triggeredOnStart: true
        running: exposureAssist.visible && !root.nativeHistogramLoader && !!liveviewLoader.item
        onTriggered: root.nativeHistogramLoader = root.findNamed(liveviewLoader.item, "histogram_loader", 0)
    }
    Binding {
        target: root.nativeHistogramLoader; property: "visible"; value: false
        when: exposureAssist.visible && !!root.nativeHistogramLoader
        restoreMode: Binding.RestoreBindingOrValue
    }
    Binding {
        target: root.nativeHistogramLoader; property: "x2vRawHistogramOwned"; value: true
        when: root.rawHistogramEnabled && recorder.videoMode && rec.session === "up" && !!root.nativeHistogramLoader
        restoreMode: Binding.RestoreBindingOrValue
    }
    ExposureAssistOverlay {
        id: exposureAssist
        anchors.fill: parent
        z: 100012
        visible: root.rawHistogramEnabled && recorder.videoMode && rec.session === "up" && !videoGallery.visible &&
                 !root.settingsOpen && !root.isoWbShown && !root.focusMagnify &&
                 !drive.driveVisible && mainContentLoader.item && mainContentLoader.item.state === "liveview" &&
                 !(experimentalUiLoader.item && experimentalUiLoader.item.exposureTabs &&
                   experimentalUiLoader.item.exposureTabs.selectedParameter !== "")
        interactionAllowed: !!root.exposureLiveModel && root.exposureLiveModel.touchInputAllowed
        histogramData: root.rawExposureHistogram
        histogramValid: root.rawExposureStatus.valid
        histogramAxis: root.rawExposureStatus.histogramAxis
        rawHighValid: root.rawExposureStatus.highValid
        rawLowValid: root.rawExposureStatus.lowValid
        high: root.rawExposureStatus.high
        low: root.rawExposureStatus.low
        avoidRects: {
            var boxes=[];
            var vm=root.exposureLiveModel;
            if (vm && vm.canShowFocusPoint) {
                var r=vm.focusRegion;
                if (r && r.width>0 && r.height>0 && r.width<=1 && r.height<=1)
                    boxes.push(Qt.rect(r.x*root.width-8,r.y*root.height-8,r.width*root.width+16,r.height*root.height+16));
            }
            return boxes;
        }
    }

    RecordingOverlay {
        id: recordingOverlay
        anchors.fill: parent
        z: 100015
        onStatusTextChanged: root.uiLog("badge", {text: statusText})
        recorder: recorder
        hardwareShutterReady: rec.backendReady
        idleBadgeVisible: false
        frameVisible: !videoGallery.visible && !root.settingsOpen
        visible: recorder.videoMode && !videoGallery.visible && !root.settingsOpen
    }

    Timer {
        id: shotDelay
        interval: 900
        property string name: ""
        onTriggered: { root.screenshot(name); interval = 900; }
    }
    Timer {
        interval: 400
        repeat: true
        running: true
        onTriggered: {
            FileRequests.read("gui-mailbox", "file:///blackbox/x2v-native-20261011/gui-cmd", function(status, text) {
                var cmd = String(text || "").replace(/\s+/g, "");
                // Whatever the file held before this GUI started is history, not a command.
                if (!root.guiCmdPrimed) { root.guiCmdPrimed = true; root.lastGuiCmd = cmd; return; }
                if (!cmd || cmd === root.lastGuiCmd) return;
                root.lastGuiCmd = cmd;
                // Diagnostics are an operator lease, never an endless product task.
                if (cmd.indexOf("diag30:")===0) {
                    root.telemetryUntil=Date.now()+30000;
                    cmd=cmd.slice(7);
                }
                if (/^diagsnapshot[0-9]+$/.test(cmd)) root.writeTelemetry(true);
                else if (/^votdiag[0-9]+$/.test(cmd)) root.startVotDiagnostics(cmd);
                else if (cmd==="votcancel" || /^vottap[0-9]+-[0-9]+$/.test(cmd)) root.votMailboxCommand(cmd);
                else if (cmd === "gallery") { root.openGallery(); shotDelay.name = "prr-gui-gallery"; shotDelay.restart(); }
                else if (cmd === "play") { root.playClip(); shotDelay.interval = 1800; shotDelay.name = "prr-gui-player"; shotDelay.restart(); }
                else if (/^shot\d*$/.test(cmd)) root.screenshot("prr-gui-cmd");
                else if (cmd === "home") { playbackController.stop(); videoGallery.visible = false; shotDelay.name = "prr-gui-home"; shotDelay.restart(); }
                else if (/^exprecord[0-9]+-[0-3]$/.test(cmd)) {
                    if (liveviewLoader.item) {
                        liveviewLoader.item.viewModel.setExpMode(Number(cmd.charAt(cmd.length - 1)));
                        recorder.start();
                    }
                }
                else if (/^expmode\d*-[0-3]$/.test(cmd)) {
                    if (liveviewLoader.item) liveviewLoader.item.viewModel.setExpMode(Number(cmd.charAt(cmd.length - 1)));
                }
                else if (/^csexpmode\d*-[0-3]$/.test(cmd)) {
                    if (root.mainModel()) root.mainModel().controlScreen.setExpMode(Number(cmd.charAt(cmd.length - 1)));
                }
                else if (/^gyroexporttoggle\d*$/.test(cmd)) { if (experimentalUiLoader.item) experimentalUiLoader.item.toggleGyroExport(); }
                else if (/^ibistoggle\d*$/.test(cmd)) { if (experimentalUiLoader.item) experimentalUiLoader.item.toggleVideoIbis(); }
                else if (/^histogramtoggle\d*$/.test(cmd)) { if (experimentalUiLoader.item) experimentalUiLoader.item.toggleHistogram(); }
                else if (cmd === "record") recorder.start();
                else if (cmd === "stoprec") recorder.stop();
                else if (/^shutter/.test(cmd)) { root.uiLog("shutter_ignored", {source: "gui_cmd"}); }
                else if (cmd === "video") recorder.setVideoMode(true);
                else if (cmd === "photo") recorder.setVideoMode(false);
                else if (cmd === "settings" || cmd === "format") {
                    if (experimentalUiLoader.item) {
                        experimentalUiLoader.item.experimentalOpen = true;
                        experimentalUiLoader.item.settingsPage = cmd === "format" ? "format" : "";
                    }
                    shotDelay.name = "prr-gui-" + cmd; shotDelay.restart();
                }
                else if (cmd === "closesettings") { if (experimentalUiLoader.item) experimentalUiLoader.item.experimentalOpen = false; }
                // codec<N>-<k>: pick profile k, as a tap on the format page does; N only makes the command new.
                else if (/^codec\d*-\d$/.test(cmd)) {
                    var k = Number(cmd.charAt(cmd.length - 1));
                    if (k < profileSelection.profiles.length) profileSelection.select(profileSelection.profiles[k].id);
                    shotDelay.name = "prr-gui-codec"; shotDelay.restart();
                }
            });
        }
    }
    // Test-only route through the existing GUI mailbox and the same controller.
    function votMailboxCommand(cmd) {
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        if (!tracker) { root.uiLog("vot_mailbox",{command:cmd,accepted:false,reason:"no_tracker"});return; }
        if (cmd==="votcancel") {
            tracker.cancel();
            root.uiLog("vot_mailbox",{command:cmd,accepted:true});
            return;
        }
        var match=/^vottap([0-9]+)-([0-9]+)$/.exec(cmd);
        if (!match) return;
        var x=Number(match[1]),y=Number(match[2]);
        var accepted=Number.isInteger(x) && Number.isInteger(y) && x>=0 && x<liveviewLoader.width && y>=0 && y<liveviewLoader.height &&
            !modeTransition.active && recorder.videoMode && rec.session==="up" && root.desiredAfContext()==="viewfinder" &&
            tracker.navigationContext==="viewfinder" && root.publishedSourcePid>0 &&
            tracker.expectedSourcePid===root.publishedSourcePid && tracker.nativeState.servicePid===root.publishedSourcePid && tracker.canRoute;
        root.uiLog("vot_mailbox",{command:cmd,accepted:accepted,publishedPid:root.publishedSourcePid});
        if (accepted) {
            var pt=Qt.point(x,y);
            tracker.preview(pt);
            tracker.tap(pt);
        }
    }
    property string lastGuiCmd: ""
    property bool guiCmdPrimed: false

    // BMP: compressing a PNG on this thread held the GUI for about a second, long enough for
    // the recording clock to skip a second in acceptance runs.
    function screenshot(name) {
        root.contentItem.grabToImage(function (r) {
            r.saveToFile("/blackbox/x2v-native-20261011/" + name + ".bmp");
        });
    }
    // Telemetry for acceptance runs, in tmpfs: what the screen shows twice a second, and the last
    // events in order. QML console output reaches no file on this camera.
    property var uiEvents: []
    function uiLog(event, detail) {
        console.info("X2V_PRR_GUI " + JSON.stringify({event: event, timestampMs: Date.now(), detail: detail}));
        uiEvents.push({t: Date.now(), e: event, d: detail});
        if (uiEvents.length > 80) uiEvents.shift();
        if (votDiagnosticUntil && votDiagnosticEvents.length<700)
            votDiagnosticEvents.push({t:Date.now(),e:event,d:detail});
    }
    function stockState() { return mainContentLoader.item ? String(mainContentLoader.item.state) : ""; }
    property bool videoMenuPending: false
    property double videoMenuDeadline: 0
    property double afNavigationUntil: 0
    function beginVideoMenu() {
        videoMenuPending = true;
        videoMenuDeadline = Date.now() + 2500;
        writeAfContext();
        menuAfWait.start();
    }
    Timer {
        id: menuAfWait
        interval: 50; repeat: true
        onTriggered: {
            var vm = liveviewLoader.item ? liveviewLoader.item.viewModel : null;
            if (vm && !vm.inSession && root.mainModel()) {
                afNavigationUntil = Date.now() + 1000;
                videoMenuPending = false;
                stop();
                root.mainModel().toggle_screen("control_screen", {});
                root.uiLog("af_menu_released", {});
            } else if (Date.now() > videoMenuDeadline) {
                stop(); videoMenuPending = false;
                root.uiLog("af_menu_timeout", {});
            }
        }
    }
    // Published by the N11a product backend, never guessed from a stale VOT file.
    property int publishedSourcePid: 0
    property double publishedRawFrames: 0
    onPublishedSourcePidChanged: {
        root.resetRawExposure();
        root.cancelPendingExposureRecord("source");
        resetShutterCounter();
        votState=({});votQuietToken="";votPendingFrame=null;
        if (publishedSourcePid>0) votRecoveryHold=false;
    }
    property bool votRecoveryHold: false
    property var votState: ({})
    property string votQuietToken: ""
    property var votPendingFrame: null
    onFrameSwapped: {
        if (votPendingFrame) { var p=votPendingFrame;votPendingFrame=null;root.uiLog("vot_overlay_frame_swapped",{nativeFrameId:p.nativeFrameId,guiAppliedAt:p.guiAt,swappedAt:Date.now()}); }
    }
    // Explicit, bounded diagnostic capture. One export avoids requiring the
    // factory service during video and avoids continuous writes to flash.
    property double votDiagnosticUntil: 0
    property string votDiagnosticToken: ""
    property double votDiagnosticStarted: 0
    property var votDiagnosticSamples: []
    property var votDiagnosticEvents: []
    property bool votAutoDiagnosticCapture: false
    function startVotDiagnostics(token) {
        votDiagnosticToken=String(token||"");votDiagnosticStarted=Date.now();
        votDiagnosticSamples=[];
        votDiagnosticEvents=uiEvents.slice(-10);
        votDiagnosticUntil=votDiagnosticStarted+6000;
        // Publish a bounded read-only receipt so the operator can wait until
        // this command was consumed before replacing the mailbox with a tap.
        root.telemetryUntil=Math.max(root.telemetryUntil,votDiagnosticUntil+500);
        root.writeTelemetry(true);
    }
    function sampleVotDiagnostics() {
        if (!votDiagnosticUntil) return;
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        var vm=liveviewLoader.item ? liveviewLoader.item.viewModel : null;
        var camera=FocusProxy.Camera;
        // null means unavailable to this Qt proxy, distinct from native false.
        function afFlag(value) { return typeof value === "boolean" ? value : null; }
        votDiagnosticSamples.push({t:Date.now(),native:votState,
            sourcePid:publishedSourcePid,rawFrameCount:publishedRawFrames,
            context:lastAfContext,contextWritten:afContextWritten,
            stock:stockState(),inSession:vm ? vm.inSession : null,
            afStatus:vm ? vm.afStatus : -1,focusMode:camera.focus_mode,
            focusPoint:Number(camera.focus_point),touchTracking:afFlag(camera.touch_tracking),
            arbitraryTracking:afFlag(camera.arbitrary_tracking),
            active:{findFocus:afFlag(camera.find_focus_active),
                    findFocusExtended:afFlag(camera.find_focus_extended_active),
                    startSession:afFlag(camera.start_session_active),
                    stopSession:afFlag(camera.stop_session_active)},
            prefId:tracker ? tracker.prefId : null,prefBody:tracker ? tracker.prefBody : null,
            prefWritten:tracker ? tracker.prefWritten : null,settingsOwned:tracker ? tracker.settingsOwned : null,
            lease:tracker ? tracker.lease : null,
            previewVisible:tracker ? tracker.previewVisible : false,
            displayRegion:tracker ? tracker.displayRegion : null});
        if (Date.now()<votDiagnosticUntil && votDiagnosticSamples.length<140) return;
        votDiagnosticUntil=0;
        var report={token:votDiagnosticToken,startedAt:votDiagnosticStarted,capturedAt:Date.now(),samples:votDiagnosticSamples,events:votDiagnosticEvents};
        FileRequests.write("vot-diagnostic", "file:///blackbox/x2v-native-20261011/vot-diagnostics.json", JSON.stringify(report));
        votDiagnosticSamples=[];votDiagnosticEvents=[];
    }
    property double votHeartbeatAt: 0
    property string votHeartbeatToken: ""
    function pollVotState() {
        var askedPid=root.publishedSourcePid;
        if (askedPid<=0) return;
        FileRequests.read("vot-state", "file:///tmp/x2v-live/vot-state.json", function(status, text) {
            if (root.publishedSourcePid!==askedPid) return;
            try {
                var v=JSON.parse(text);
                root.votState=v.servicePid===askedPid ? v : ({});
            } catch (e) { root.votState=({}); }
        });
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        // This token is needed only while transferring AF ownership. Polling
        // it during an established lock adds no information.
        if (tracker && tracker.lease.phase==="claiming") {
            FileRequests.read("vot-quiet", "file:///tmp/x2v-live/vot-af-quiet", function(status, text) {
                if (root.publishedSourcePid===askedPid) root.votQuietToken=String(text || "").trim();
            });
        }
        if (!tracker || !tracker.ownsInput) { votHeartbeatToken="";return; }
        var now=Date.now(),token=tracker.ownerToken;
        if (token!==votHeartbeatToken || now-votHeartbeatAt>=1000) {
            if (FileRequests.write("vot-heartbeat", "file:///tmp/x2v-live/vot-owner", token+" "+Math.floor(now/1000)+"\n")) {
                votHeartbeatAt=now;votHeartbeatToken=token;
            }
        }
    }

    Timer { interval:50;repeat:true;running:recorder.videoMode || (!!liveviewLoader.item && liveviewLoader.item.touchTracking.ownsInput);onTriggered:{root.pollVotState();root.sampleVotDiagnostics();} }
    // lastAfContext is the desired GUI state; afContextWritten is only
    // advanced after the single in-flight write is read back successfully.
    property string lastAfContext: ""
    property string afContextWritten: ""
    property var afContextInFlight: null
    property double afContextStartedAt: 0
    property double afContextRetryAt: 0
    Connections {
        target: liveviewLoader.item ? liveviewLoader.item.viewModel : null
        function onRequestedLvMainStateChanged() { root.writeAfContext(); }
        function onVideoAfContextRequested() { root.writeAfContext(); }
        function onVideoExposureChangeFinished(result) {
            root.uiLog("exposure_change", {result: result});
            root.finishExposureRecord(result);
        }
        function onVideoExposureChangePendingChanged() {
            Qt.callLater(function() {
                var vm = liveviewLoader.item ? liveviewLoader.item.viewModel : null;
                if (root.pendingRecordAfterExposure && (!vm || !vm.videoExposureChangePending))
                    root.finishExposureRecord("cancelled");
            });
        }
    }
    function desiredAfContext() {
        var vm = liveviewLoader.item ? liveviewLoader.item.viewModel : null;
        var selector = vm ? String(vm.requestedLvMainState) : "";
        var exposureNavigation = vm && (vm.videoExposureChangePending ||
            selector === "exp_mode_selector" || selector === "popup_exp_mode");
        var context = !modeTransition.active && recorder.videoMode && rec.session === "up" && root.stockState() === "liveview" &&
                      !videoMenuPending && !exposureNavigation && Date.now() >= afNavigationUntil && !videoGallery.visible && !root.settingsOpen && !drive.driveVisible ? "viewfinder" : "navigation";
        return root.votRecoveryHold ? "navigation" : context;
    }
    function writeAfContext() {
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        var baseContext=desiredAfContext();
        // Navigation/recovery wins even while an old target is draining.
        var context=baseContext==="viewfinder" && tracker && tracker.ownsInput ? "tracking:"+tracker.ownerToken : baseContext;
        if (context!==lastAfContext) lastAfContext=context;
        root.pumpAfContext();
    }
    function pumpAfContext() {
        if (root.afContextInFlight) {
            if (Date.now()-root.afContextStartedAt<2000) return;
            // Retry only after aborting the previous request: a second PUT
            // must never overlap an earlier request that can still finish.
            var expired=root.afContextInFlight;
            try { expired.abort(); }
            catch (error) { root.uiLog("af_context_abort_failed",{context:root.lastAfContext});return; }
            if (root.afContextInFlight===expired) {
                expired.onreadystatechange=null;root.afContextInFlight=null;root.afContextStartedAt=0;
                root.afContextRetryAt=Date.now()+250;
                root.uiLog("af_context_timeout",{context:root.lastAfContext});
            }
            return;
        }
        if (!root.lastAfContext || root.lastAfContext===root.afContextWritten ||
            Date.now()<root.afContextRetryAt) return;
        var sent=root.lastAfContext;
        var url="file:///tmp/x2v-product/af-context";
        var put=new XMLHttpRequest();
        root.afContextInFlight=put;root.afContextStartedAt=Date.now();
        function finish(request,ok) {
            if (root.afContextInFlight!==request) return;
            request.onreadystatechange=null;
            root.afContextInFlight=null;root.afContextStartedAt=0;
            if (ok) { root.afContextWritten=sent;root.afContextRetryAt=0; }
            else { root.afContextRetryAt=Date.now()+250;root.uiLog("af_context_io_failure",{context:sent}); }
            Qt.callLater(function() { root.writeAfContext(); });
        }
        put.onreadystatechange=function() {
            if (put.readyState!==4 || root.afContextInFlight!==put) return;
            put.onreadystatechange=null;
            if (put.status!==0 && put.status!==200) { finish(put,false);return; }
            // Qt local-file status 0 may be either success or failure; verify
            // the bytes before counting this write as published.
            var get=new XMLHttpRequest();
            root.afContextInFlight=get;root.afContextStartedAt=Date.now();
            get.onreadystatechange=function() {
                if (get.readyState!==4 || root.afContextInFlight!==get) return;
                finish(get,(get.status===0 || get.status===200) && String(get.responseText||"").trim()===sent);
            };
            try { get.open("GET",url);get.send(); }
            catch (error) { finish(get,false); }
        };
        try { put.open("PUT",url);put.send(sent); }
        catch (error) { finish(put,false); }
    }
    // A small startup receipt, then explicit single snapshots or a 30s lease.
    // AF context continues to update at the original rate after diagnostics end.
    property double telemetryUntil: Date.now()+4000
    function writeTelemetry(force) {
        writeAfContext();
        if (force!==true && Date.now()>=root.telemetryUntil) return;
        var fv = liveviewLoader.item ? liveviewLoader.item.viewModel : null;
        var s = {diagnosticsActive:Date.now()<root.telemetryUntil,votDiagnosticToken:root.votDiagnosticToken,
                 votDiagnosticStarted:root.votDiagnosticStarted,votDiagnosticUntil:root.votDiagnosticUntil,
                 fileRequests:FileRequests.stats(),focusPoint: FocusProxy.Camera.focus_point,
                 expMode: fv ? fv.expMode : -1, exposurePending: fv ? fv.videoExposureChangePending : false,
                 focusSession: fv ? fv.inSession : false,
                 focusCanChange: fv ? fv.canChangeFocusPoint : false,
                 focusTouch: fv ? fv.focusTouchAllowed : false,
                 focusVideoMove: fv ? fv.videoCanMoveFocusPoint : false,
                 afStatus: fv ? fv.afStatus : -1, afNav: liveviewLoader.item ? liveviewLoader.item.videoAfNavigation : false, screenStatus: liveviewLoader.item ? liveviewLoader.item.viewModel.screenStatus : -1, t: Date.now(), up: rec.uptime, seenAgeMs: rec.seenAt ? Date.now() - rec.seenAt : -1,
                 badge: recordingOverlay.statusText, badgeVisible: recordingOverlay.visible, notice: noticeText.visible ? noticeText.text : "",
                 modeSwitchActive:modeTransition.active,modeSwitchTarget:modeTransition.targetMode,
                 modeSwitchPainted:modeTransition.painted,
                 handoffSuppressedCount:mainContentLoader.item ? mainContentLoader.item.handoffSuppressedCount : 0,
                 phase: rec.phase, fresh: rec.fresh, mode: rec.mode, session: rec.session, profile: rec.profileId,
                 nativeHistogramOwned: root.nativeHistogramLoader ? root.nativeHistogramLoader.x2vRawHistogramOwned : false,
                 nativeHistogramActive: root.nativeHistogramLoader ? root.nativeHistogramLoader.active : false,
                 nativeHistogramRequestedInterval: root.nativeHistogramLoader ? root.nativeHistogramLoader.x2vHistogramRequestedInterval : -2,
                 rawHistogramSequence: root.rawExposureFrame ? root.rawExposureFrame.sequence : 0,
                 rawHistogramSourcePid: root.rawExposureFrame ? root.rawExposureFrame.pid : 0,
                 rawHistogramBinsLength: root.rawExposureHistogram.length,
                 histogramEnabled: root.rawHistogramEnabled, histogramVisible: exposureAssist.visible, rawHistogramValid: root.rawExposureStatus.valid, rawHighValid: root.rawExposureStatus.highValid, rawHigh: root.rawExposureStatus.high, gallery: videoGallery.visible, clips: playbackController.clips.length, playing: playbackController.active,
                 firstClip: playbackController.clips.length ? playbackController.clips[0].id : "",
                 settings: !!root.settingsOpen, drive: drive.driveVisible, stock: root.stockState(),
                 keyHooked: root.keyHooked, browseHooked: root.browseHookItem !== null, preferenceHooked: root.arbitraryIntentHookReady,
                 nativeShutter: root.nativeShutter, keyOverride: root.videoShutterOverride,
                 focusMagnify: root.focusMagnify, playbackPhase: playbackController.phase,
                 canPause: playbackController.canPause, canResume: playbackController.canResume,
                 pvShown: residentPreview.shown, pvVisible: residentPreview.visible, ispView: root.ispView,
                 recButton: {visible: false, shutterReady: root.shutterCounterReady, sourcePid: root.shutterCounter.pid},
                 isoWb: root.isoWbShown, events: uiEvents};
        FileRequests.write("gui-telemetry", "file:///tmp/x2v-product/gui-state.json", JSON.stringify(s));
    }
    Timer { interval: 500; repeat: true; running: true; onTriggered: root.writeTelemetry() }
    // Which Qt keys the stock mapping gives each body function, for the acceptance runs' key
    // injection: read from KeyFn itself rather than found by pressing buttons.
    function logKeymap() {
        var fns = ["Menu", "Play", "Escape", "Select", "Enter", "HalfPress", "Ael", "Afd", "Cross", "Square",
                   "JstkCenter", "JstkUp", "JstkDown", "JstkLeft", "JstkRight", "ZoomIn", "Left", "Right", "Up", "Down"];
        var buttons = ["E_Button_FullPress", "E_Button_HalfPress", "E_Button_Play", "E_Button_Menu", "E_Button_IsoWb", "E_Button_Afd", "E_Button_Ael"];
        var map = {}, keys = [];
        for (var c = 32; c < 127; c++) keys.push(c);
        for (var s = 0x01000000; s < 0x01000100; s++) keys.push(s);
        try {
            for (var n = 0; n < keys.length; n++) {
                var k = keys[n];
                for (var i = 0; i < fns.length; i++)
                    if (KeyFn[fns[i]] !== undefined && KeyFn.isFn(k, 0, KeyFn[fns[i]])) (map[fns[i]] = map[fns[i]] || []).push(k);
                for (var j = 0; j < buttons.length; j++)
                    if (KeyFn[buttons[j]] !== undefined && KeyFn.isButton(KeyFn[buttons[j]], k)) (map[buttons[j]] = map[buttons[j]] || []).push(k);
            }
        } catch (e) { map.error = String(e); }
        uiLog("keymap", map);
    }
    Connections {
        target: rec
        function onPhaseChanged() { root.uiLog("phase", {phase: rec.phase}); }
        function onFreshChanged() { root.uiLog("fresh", {fresh: rec.fresh, up: rec.uptime}); }
        function onSessionChanged() { root.uiLog("session", {session: rec.session}); }
        function onModeChanged() { root.uiLog("mode", {mode: rec.mode}); }
    }
    Connections {
        target: mainContentLoader.item
        ignoreUnknownSignals: true
        function onStateChanged() {
            var s = root.stockState();
            root.uiLog("stock_state", {state: s});
            // The prompt turned the stock live view off: the viewfinder screen needs it reported on.
            if (s === "control_screen" && root.lastStockState === "usb_connected" && recorder.videoMode && rec.session === "up")
                root.writeCmd("live_view_on");
            // A still on the RAW graph hangs until the battery comes out. The shutter is gated;
            // anything that still reaches exposing (a leftover photo control, a touch) is cancelled.
            if (s === "exposing" && recorder.videoMode && rec.session === "up") {
                root.uiLog("still_blocked", {from: root.lastStockState});
                root.writeCmd("live_view_on");
            }
            root.lastStockState = s;
        }
    }
    Connections {
        target: videoGallery
        function onVisibleChanged() {
            root.uiLog("gallery", {visible: videoGallery.visible, clips: playbackController.clips.length});
            if (videoGallery.visible) root.focusMagnify = false;
            // The gallery took the focus; left with it, the body keys reached nothing.
            if (!videoGallery.visible) root.restoreStockFocus();
        }
    }
    Connections {
        target: experimentalUiLoader.item
        ignoreUnknownSignals: true
        function onExperimentalOpenChanged() {
            if (!experimentalUiLoader.item.experimentalOpen) root.restoreStockFocus();
            else root.focusMagnify = false;
        }
    }
    function restoreStockFocus() {
        if (liveviewLoader.item) liveviewLoader.item.forceActiveFocus();
        root.uiLog("focus", {to: "liveview"});
    }

    property bool focusMagnify: false
    property bool liveviewZoomPatched: false
    property var liveviewZoomAttemptedVm: null
    function toggleFocusMagnify() {
        if (!recorder.videoMode || rec.session !== "up" || videoGallery.visible) return;
        focusMagnify = !focusMagnify;
        root.uiLog("focus_magnify", {on: focusMagnify, isp: root.ispView});
    }
    function patchLiveviewZoom() {
        var img = liveviewLoader.item;
        if (!img || !img.viewModel) return;
        var vm = img.viewModel;
        if (vm===liveviewZoomAttemptedVm) return;
        liveviewZoomAttemptedVm=vm;
        liveviewZoomPatched=false;
        try {
            vm.zoomInCurrentFocusPoint = function () { root.toggleFocusMagnify(); };
            vm.zoom = function (x, y) { root.toggleFocusMagnify(); };
            vm.exitZoom = function () { root.focusMagnify = false; };
            liveviewZoomPatched = true;
            root.uiLog("zoom_hook", {installed: true});
        } catch (e) {
            root.uiLog("zoom_hook", {installed: false, error: String(e)});
        }
    }
    Connections {
        target: rec
        function onSessionChanged() { if (rec.session !== "up") root.focusMagnify = false; }
        function onModeChanged() { if (rec.mode !== "video") root.focusMagnify = false; }
    }

    Item {
        id: magnifyLayer
        z: 100008
        anchors.fill: parent
        visible: root.focusMagnify && rec.session === "up" && !videoGallery.visible && !root.settingsOpen
        clip: true
        Rectangle { anchors.fill: parent; color: "black" }
        Image {
            width: parent.width * 4
            height: parent.height * 4
            x: (parent.width - width) / 2
            y: (parent.height - height) / 2
            fillMode: Image.PreserveAspectCrop
            asynchronous: true
            cache: false
            source: residentPreview.front ? pvB.source : pvA.source
        }
    }

    Timer { interval: 250; repeat: true; running: true; onTriggered: root.pollRec() }
    Timer { interval: 100; repeat: true; running: rec.phase === "recording" || recorder.shownSeconds > 0; onTriggered: recorder.tick() }
    Component.onCompleted: { root.readGyroExportPreference(); root.readVideoIbisPreference(); root.readHistogramPreference(); root.writeCmd("hello"); Qt.callLater(root.logKeymap); }
    // Playback goes through toggle_screen, not keyPressed: its hook needs no key hook.
    Timer { interval: 800; running: !!mainContentLoader.item; repeat: true; onTriggered: { root.installKeyHook(); root.installBrowseHook(); root.installArbitraryIntentHook(); root.patchLiveviewZoom(); } }
    Timer { interval: 2500; running: true; onTriggered: root.screenshot("prr-gui-live") }
}
