    // One explicit arm buys at most one clip and one HDR grant. Latch even if
    // no usable image has arrived or the window never became visible.
    signal trialEnded(string reason)
    property bool spent: false
    property string lastExit: ""
    property int armSession: -1
    property bool exiting: false
    property double stillRenewed: 0
    onActiveChanged: if (active && !fenced && !draining && !view && !owned) {
        spent=false;
        armSession=-1;
        lastExit="";
    }
    function disarm(why) {
        if (spent) return;
        spent=true;
        lastExit=why;
        firstPair.stop();
        // pageOK can be emitting its own change. Do not invalidate that
        // binding from its handler. The spent flag blocks offers immediately.
        Qt.callLater(notifyEnd);
    }
    function notifyEnd() {
        if (spent) trialEnded(lastExit);
    }
    function sessionCheck() {
        if (spent || !active || !rgbSurface || !rgbSurface.activeSource || rgbSurface.closing) return;
        if (armSession<0) armSession=rgbSurface.activeSession;
        else if (armSession!==rgbSurface.activeSession) leave("session-change");
    }
    readonly property bool awaitInput: active && !spent && !!rgbSurface &&
        !!rgbSurface.activeSource && !rgbSurface.closing && !!rgbSurface.session &&
        (rgbSurface.lastPhase==="playing" || rgbSurface.lastPhase==="paused" || rgbSurface.lastPhase==="ended")
    onAwaitInputChanged: if (awaitInput && !fenced && !draining && !job && !firstPair.running) {
        sessionCheck();
        if (!spent) firstPair.start();
    }
    Timer { id:firstPair; interval:1400; onTriggered:if (!lane.spent && !lane.job) lane.leave("no-first-pair") }
    Connections {
        target:lane.rgbSurface
        function onActiveSourceChanged() {
            if (!lane.active || lane.spent) return;
            if (lane.rgbSurface.activeSource) lane.sessionCheck();
            else if (lane.armSession>=0) lane.leave("source-closed");
        }
        function onStaticProof(st) {
            // The per-command and source checks are not optional. The image
            // must have actually swapped and the player must still report it.
            if (!lane.showing || !lane.usable || !lane.view || !lane.view.front) return;
            var v=lane.view.front.packet;
            if (v.motion===true || v.serial!==lane.view.lastPresent || !lane.matches(v) ||
                st.source!==v.source || st.phase!==v.phase || st.generation!==v.generation ||
                st.index!==v.frameIndex || st.hdrSerial!==v.serial) return;
            var now=Date.now();
            if (now-stillRenewed>=1500 || now<stillRenewed) {
                stillRenewed=now;
                lane.renew(lane.view);
            }
        }
    }

