    // Backpressure is bounded to a single display interval. A complete
    // newer packet replaces the queued one, never the presented texture.
    property int paced:0
    property double cadenceMs:33
    property int lastMotionCommand:-1
    property double lastMotionTime:0
    property int segments:0
    property int tableOnly:0
    property int replacements:0
    property int normalPeakMs:0
    property double playMs:0
    property int transitions:0
    Timer {
        id: pulse
        onTriggered: surface.loadNext(true)
    }
    function watchMotion(now) {
        if (snap.motion!==true) {
            lastMotionCommand=-1;
            return;
        }
        if (lastMotionCommand!==snap.operationEpoch || now<lastMotionTime) {
            ++segments;
            cadenceMs=33;
            lastMotionCommand=snap.operationEpoch;
        } else {
            var dt=now-lastMotionTime;
            normalPeakMs=Math.max(normalPeakMs,dt);
            playMs+=dt;
            ++transitions;
            if (dt>0 && dt<=180)
                cadenceMs=0.75*cadenceMs+0.25*dt;
        }
        lastMotionTime=now;
    }
    function confirmTable() {
        // A table handover is independent of a new video image. A frame
        // already presented in this clip is sufficient to confirm the table.
        // This must not renew the frame lease, manual-operation or gap timer.
        if (!handover.running && targetUrl===landedUrl && landedHead===Constants.panelHeadRoom) return;
        handover.stop();
        refreshLog(landedUrl!==""?"updated-swap":"initial-swap");
        landedUrl=targetUrl;
        landedHead=Constants.panelHeadRoom;
    }
    function flushQueued() {
        if (!retired && queue && !pending) loadNext();
    }
    function canRequest() {
        if (retired || !front || !front.loaded || front.invalid || !control.recent(front.packet)) return false;
        var elapsed=Date.now()-front.accepted;
        return elapsed>=0 && elapsed<=(front.packet.motion===true?180:900);
    }

