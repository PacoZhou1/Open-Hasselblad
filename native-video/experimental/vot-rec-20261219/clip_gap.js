// Hold only an existing, same-session lock over a short publishing gap.
// Stale samples never establish/refresh a target. The last receipt is a hard bound.
function deferClipRead(s, event, c, now) {
    if (!s.acquired || (s.phase!=="locked" && s.phase!=="af_wait") ||
        !(c.clipBusy || s.clipWait) || c.sourceValid!==false ||
        !c.enabled || !c.video || !c.sharedMl || !c.sameSource || !s.epoch ||
        s.epoch!==c.epoch || !c.inSession || c.context!=="viewfinder" ||
        c.manual || c.focusMode!==4 || c.focusArea!==2 || c.objectDetection!==0 ||
        !c.settingsOwned || c.touchTracking!==true || c.arbitraryTracking!==true ||
        !Number.isFinite(c.age) || c.age<500 || c.age>=1600 ||
        !(now>=s.receiptAt && now-s.receiptAt<1600) ||
        (event.type!=="tick" && event.type!=="point_readback" && event.type!=="receipt")) return false;
    s.phase="af_wait";
    s.reason="clip_read_gap";
    s.clipWait=true;
    return true;
}
