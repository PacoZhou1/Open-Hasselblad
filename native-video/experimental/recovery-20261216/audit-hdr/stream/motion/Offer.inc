    // No new owner while a valid clip is merely pausing/resuming/seeking.
    // Processing an explicit stop, clip switch or page loss always leaves.
    function sameClip(v) {
        var s=rgbSurface;
        return !!v && !!s && !s.closing && !!s.activeSource && s.activeSession>=0 &&
            v.source===s.activeSource && v.sessionId===s.activeSession;
    }
    function aligned(v) {
        var s=rgbSurface;
        return sameClip(v) && !s.posting && s.activeRequest===v.requestId &&
            s.operationEpoch===v.operationEpoch && s.lastPhase===v.phase &&
            (v.phase==="playing" || v.phase==="paused" || v.phase==="ended");
    }
    function recent(v) {
        if (!aligned(v)) return false;
        var delta=rgbSurface.lastGeneration-v.generation;
        return delta===0 || (v.motion===true && delta>=0 && delta<=3);
    }
    function matches(v) {
        return aligned(v) && v.generation===rgbSurface.lastGeneration;
    }
    function offer(v) {
        if (!v) {
            if (view && owned && sameClip(job) && pageOK && !draining) view.enterGap("withdrawn");
            else leave("withdrawn");
            return;
        }
        if (!Number.isSafeInteger(v.serial) || v.serial<=lastSerial) return;
        lastSerial=v.serial;
        if (!pageOK || broken || !Pair.shape(v) || !matches(v) ||
            (Constants.hdrRendering && !owned)) {
            discard(v);
            if (!v.motion || diagnostic) note("declined");
            return;
        }
        if (job && !sameClip(job)) leave("clip");
        if (view && !draining) {
            job=v;
            view.queuePair(v);
            return;
        }
        if (job) discard(job);
        job=v;
        if (!draining && !settling) prepare();
    }
    function renew(win) {
        if (win===view && owned && !draining && showing) lease.restart();
    }
