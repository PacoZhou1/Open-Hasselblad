    // An unclaim without a stop ACK is drained by the AF watcher. Only the
    // owner which lost freshness may then clear the residual selection.
    property var abandonedPoint: null
    function finishAbandon() {
        var a=abandonedPoint;
        if (!a) return;
        var c=snapshot();
        if (!c.video || c.servicePid!==a.pid || c.manual || c.focusMode!==4 ||
            c.focusArea!==2 || c.objectDetection!==0 || c.focusPoint!==a.point ||
            lease.generation!==a.generation || (c.sourceValid &&
            (c.epoch!==a.epoch || c.nativeSeedSeq!==a.seed))) {
            abandonedPoint=null;
            return;
        }
        if (!c.sourceValid || !c.preferenceReady || c.afCommandBusy || c.inSession ||
            root.ownsInput || Camera.af_status!==1) return;
        if (!a.armed) {
            a.armed=true;
            queuePreference("arm",false);
            return;
        }
        abandonedPoint=null;
        staleTargetSuppressed=true;
        Camera.touch_tracking=false;
        if ((a.point&0xc0000000)!==0) Camera.focus_point=(a.point&0x3fffffff)>>>0;
        writeArbitrary(false);
        root.controlEvent("stale_owner_cleared",{pid:a.pid,generation:a.generation});
    }
