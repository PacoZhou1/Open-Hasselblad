"""Apply to a verified A7 GUI. The recorder, stock AF watchdog and six-shot paths are untouched."""
from pathlib import Path
HERE = Path(__file__).resolve().parent

def one(s,before,after):
    if s.count(before)!=1:
        raise ValueError('unexpected anchor: '+before[:100])
    return s.replace(before,after)

def control(s):
    s=one(s,'function step(previous, event, c, now) {',
          (HERE/'clip_gap.js').read_text()+'\nfunction step(previous, event, c, now) {')
    s=one(s,'    var warming=s.fromSuppressed', '''    if (deferClipRead(s,event,c,now)) return {state:s,effects:out};
    var warming=s.fromSuppressed''')
    s=one(s,'s.acquired=false;s.progressSeq=c.sourceSeq;', 's.acquired=false;s.clipWait=false;s.progressSeq=c.sourceSeq;')
    s=one(s,'            s.lastSeq=r.frameSeq;', '            s.clipWait=false;s.lastSeq=r.frameSeq;')
    s=one(s,'now-s.receiptAt>=600','now-s.receiptAt>=(s.clipWait ? 1600 : 600)')
    return s

def track(s):
    s=one(s,'    property bool videoMode: false', '''    property bool videoMode: false
    property bool clipBusy: false
    readonly property bool trackingGesture: videoMode && !!viewModel &&
        !viewModel.isAfDisabledByFocusRingInMf && Camera.focus_mode===4 &&
        Camera.focus_area===2 && Camera.object_detection===0''')
    s=one(s,'        return {enabled:trialEnabled,video:videoMode,sharedMl:sharedMl,context:navigationContext,',
          '''        return {enabled:trialEnabled,video:videoMode,sharedMl:sharedMl,context:navigationContext,
            clipBusy:clipBusy,age:Date.now()-Number(nativeState.observedAt),
            sameSource:expectedSourcePid>0 && nativeState.servicePid===expectedSourcePid,''')
    s=one(s,'    function quietReturn(previous) {',
          (HERE/'recover.inc').read_text()+'''\n    function quietReturn(previous) {
        finishAbandon();''')
    s=one(s,'        var result=Control.step(lease,event,c,Date.now());','''        var previousLease=lease;
        var result=Control.step(lease,event,c,Date.now());''')
    s=one(s,'} else if (e.type==="abandon_settings") { settingsOwned=false;previewVisible=false;lossVisible=false; }','''} else if (e.type==="abandon_settings") {
                if (c.settingsOwned && c.video && c.sameSource && c.epoch===previousLease.epoch &&
                    previousLease.acquired && c.touchTracking===true && c.arbitraryTracking===true &&
                    Number.isInteger(c.focusPoint) && Number.isInteger(c.nativeSeedSeq)) {
                    abandonedPoint={pid:c.servicePid,epoch:c.epoch,generation:previousLease.generation,
                        seed:c.nativeSeedSeq,point:c.focusPoint,armed:false};
                }
                settingsOwned=false;previewVisible=false;lossVisible=false;
            }''')
    s=one(s,'    function userArbitraryIntent(value) {','    function userArbitraryIntent(value) {\n        abandonedPoint=null;')
    s=one(s,'    onExpectedSourcePidChanged: { traceRouteContext', '    onExpectedSourcePidChanged: { abandonedPoint=null;traceRouteContext')
    s=one(s,'    onNativeStateChanged: {\n        dispatch({type:"tick"});','''    onNativeStateChanged: {
        // A resumed frame must be inspected before the old receipt can expire.
        if (!nativeState || !nativeState.result || !lease.acquired)
            dispatch({type:"tick"});''')
    return s

def touches(s):
    s=one(s,'            if (!touchVot.canPreview) return false;', '''            if (!touchVot.canPreview) return touchVot.trackingGesture && !root.viewModel.isZoomed;''')
    s=one(s,'            if (touchVot.canPreview && !touchVot.canRoute) {','''            if (touchVot.trackingGesture && !touchVot.canPreview && !root.viewModel.isZoomed) return;
            if (touchVot.canPreview && !touchVot.canRoute) {''')
    return s

def main(s):
    return one(s,'            item.touchTracking.sharedMl=Qt.binding(function() {','''            item.touchTracking.clipBusy=Qt.binding(function() {
                return rec.phase==="starting" || rec.phase==="recording" || rec.phase==="finalizing";
            });
            item.touchTracking.sharedMl=Qt.binding(function() {''')

TRANSFORMS={'TouchTrackingController.js':control,'VideoTouchTracking.qml':track,
            'X2VLiveViewImage.qml':touches,'main.qml':main}
