
// An abandoned lease may be released only when the current service has
// advanced, the stock session is fully idle, and no old target remains.
// This function never starts AF or changes the user's selection.
function quietReturn(previous, c, now) {
    if (!c || c.sourceValid!==true || !c.epoch || !(c.servicePid>0) ||
        c.video!==true || c.manual!==false || c.focusMode!==4 ||
        c.preferenceReady!==true || c.settingsOwned!==false ||
        c.inSession!==false || c.afRunning!==false || c.afCommandBusy!==false ||
        c.touchTracking!==false || c.arbitraryTracking!==false ||
        !Number.isInteger(c.focusPoint) || c.focusPoint<0 || c.focusPoint>=0x40000000 ||
        !Number.isInteger(c.rawFrameCount) || c.rawFrameCount<=0 || !Number.isFinite(now))
        return null;
    if (!previous || previous.epoch!==c.epoch || previous.pid!==c.servicePid ||
        previous.point!==c.focusPoint || now<previous.at || now-previous.at>2200 ||
        c.rawFrameCount<previous.frames)
        return {pid:c.servicePid,epoch:c.epoch,point:c.focusPoint,frames:c.rawFrameCount,at:now};
    if (now-previous.at>=1100 && c.rawFrameCount>previous.frames)
        return {ready:true};
    return previous;
}
