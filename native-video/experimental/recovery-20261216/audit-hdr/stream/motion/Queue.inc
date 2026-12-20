    // At most one displayed, one loading, and one replaceable queued snapshot.
    // The one Stock.HblImageShader item, lut and playback Window persist.
    property var front: null
    property var pending: null
    property var queue: null
    property bool expiring: false
    property bool confirmed: false
    property int acceptedCount: 0
    property int submittedCount: 0
    property int staleCount: 0
    property int loadedCount: 0
    property int lastPresent: 0
    property int firstPresent: 0
    property int lastIndex: -1
    property string lastPhase: ""
    property double lastAge: 0
    property double gapStart: 0
    readonly property var base: front ? front.base : empty
    readonly property var gain: front ? front.gain : empty
    readonly property bool fresh: !!front && !!control && !expiring && control.recent(front.packet)
    readonly property bool frontReady: confirmed && fresh
    readonly property bool loaded: !!front && front.loaded
    readonly property bool failed: (front && front.invalid) || lut.status===Image.Error ||
        effect.status===ShaderEffect.Error
    Component { id: pairFactory; MotionPair {} }
    Image { id: empty; visible:false }
    function markMotion(why) {
        console.info("X2V_HDR_MOTION",JSON.stringify({
            event:why,t:Date.now(),epoch:control?control.gateEpoch:-1,
            frame:lastIndex,serial:lastPresent,phase:lastPhase,initial:firstPresent,
            received:acceptedCount,loaded:loadedCount,submitted:submittedCount,
            stale:staleCount,ageMs:lastAge,swaps:swaps,headroom:Constants.panelHeadRoom,
            hostFocus:!!hostWindow && !!hostWindow.activeFocusItem,
            lut:landedUrl,shared:Constants.hdrRendering,showing:!!control && control.showing
        }));
    }
    function dropQueued() {
        if (!queue) return;
        var p=queue.packet;
        queue=null;
        ++staleCount;
        if (producer) producer.releaseHdr(p.serial);
    }
    function resetPairs() {
        loading.stop(); age.stop(); grab.stop();
        confirmed=false; expiring=false;
        dropQueued();
        var old=front, incoming=pending;
        front=null;pending=null;
        if(old) old.retire();
        if(incoming) incoming.retire();
    }
    function enterGap(why) {
        if (retired) return;
        resetPairs();
        if (!gap.running) {
            gapStart=Date.now();
            gap.start();
            markMotion(why);
        }
    }
    Timer {
        id:gap
        interval:900
        onTriggered: if(!surface.retired && surface.control) surface.control.leave("no-fresh-pair")
    }
    Timer {
        id:age
        onTriggered: if (!surface.retired && surface.front && surface.front.packet.motion===true) {
            surface.expiring=true;
            surface.confirmed=false;
            if (!gap.running) gap.start();
        }
    }
    Timer {
        id:loading
        onTriggered: if(surface.pending) surface.rejectPair(surface.pending,"load-timeout")
    }
    function queuePair(v) {
        ++acceptedCount;
        if ((front && !control.aligned(front.packet)) ||
            (pending && !control.aligned(pending.packet))) enterGap("discontinuity");
        dropQueued();
        queue={packet:v,accepted:Date.now()};
        loadNext();
    }
    function loadNext() {
        if (retired || pending || !queue) return;
        var q=queue;
        if (!control.recent(q.packet) || (q.packet.motion===true && Date.now()-q.accepted>180)) {
            dropQueued(); return;
        }
        queue=null;
        pending=pairFactory.createObject(imageLayer,{sink:surface,packet:q.packet,
                       producer:producer,accepted:q.accepted});
        if (!pending) {
            producer.releaseHdr(q.packet.serial);
            control.leave("pair-create-error");
            return;
        }
        loading.interval=q.packet.motion===true ? 180 : 900;
        loading.start();
    }
    function rejectPair(slot,why) {
        if (retired || pending!==slot) return;
        loading.stop();
        ++staleCount;
        pending=null;
        slot.retire();
        if (why==="image-error") {control.leave(why);return;}
        loadNext();
    }
    function commitPair(slot) {
        if (retired || pending!==slot || !slot.loaded || slot.invalid) return;
        var v=slot.packet, delay=Date.now()-slot.accepted;
        if (!control.recent(v) || (v.motion===true && delay>180)) {
            rejectPair(slot,"expired"); return;
        }
        loading.stop(); age.stop();
        var previous=front;
        if (!previous || previous.packet.phase!==v.phase || !fresh || !v.motion) confirmed=false;
        pending=null;
        snap=v;
        front=slot;
        expiring=false;
        ++loadedCount;
        if (v.motion===true) {
            age.interval=Math.max(1,180-delay);
            age.start();
        }
        if (previous) previous.retire();
        if (!control.owned) Qt.callLater(changed);
        else requestUpdate();
        loadNext();
    }
    function presented() {
        var phaseChange=lastPhase!==snap.phase;
        if (!confirmed) {confirmed=true;gap.stop();}
        if (lastPresent===snap.serial) return;
        ++submittedCount;
        lastAge=Date.now()-front.accepted;
        lastPresent=snap.serial; lastPhase=snap.phase; lastIndex=snap.frameIndex;
        if (!firstPresent) firstPresent=lastPresent;
        control.renew(surface);
        if (phaseChange || (control.diagnostic && submittedCount%15===0)) markMotion("present");
    }
    Component.onDestruction: {
        if (queue && producer) producer.releaseHdr(queue.packet.serial);
    }
