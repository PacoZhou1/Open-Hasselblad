"""Restore ordinary AF only after the native lease has genuinely drained."""
from switch import one,HERE
import re
def controller(s):
    return s+'\n'+(HERE/'af_quiet.js').read_text()
def tracker(s):
    return one(s,'    function snapshot() {','''    function quietReturn(previous) {
        if (root.ownsInput || !root.viewModel) return null;
        return Control.quietReturn(previous,root.snapshot(),Date.now());
    }
    function snapshot() {''')
def main(s):
    s=one(s,'    property bool votRecoveryHold: false','''    property bool votRecoveryHold: false
    property var afQuietObservation: null
    property double afAuditAt: 0
    property int afWriteGeneration: 0
    function reconcileAfContext() {
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        if (votRecoveryHold && rec.fresh && rec.backendReady && root.publishedSourcePid>0 &&
                root.afContextWritten==="navigation" && !afContextInFlight &&
                !modeTransition.active && !rec.usbHold && tracker) {
            afQuietObservation=tracker.quietReturn(afQuietObservation);
            if (afQuietObservation && afQuietObservation.ready) {
                afQuietObservation=null;
                votRecoveryHold=false;
                root.uiLog("vot_idle_recovered",{pid:root.publishedSourcePid});
            }
        } else afQuietObservation=null;
        // The watch process may revoke an expired claim. Never reclaim an
        // expired target or write over navigation or a new PID on late read.
        var at=Date.now();
        if (!rec.backendReady || !rec.fresh || !recorder.videoMode || rec.usbHold ||
                !tracker || tracker.ownsInput || root.desiredAfContext()!=="viewfinder" ||
                !root.publishedSourcePid || lastAfContext!=="viewfinder" ||
                afContextWritten!=="viewfinder" || afContextInFlight ||
                (at>=afAuditAt && at-afAuditAt<1800)) return;
        afAuditAt=at;
        var owner=root.publishedSourcePid, generation=root.afWriteGeneration;
        FileRequests.read("af-context-audit","file:///tmp/x2v-product/af-context",function(status,text) {
            if ((status!==0 && status!==200) || String(text||"").trim()==="viewfinder" ||
                    generation!==root.afWriteGeneration || root.afContextInFlight ||
                    root.publishedSourcePid!==owner || !rec.fresh || !rec.backendReady ||
                    rec.usbHold || root.lastAfContext!=="viewfinder" ||
                    root.desiredAfContext()!=="viewfinder") return;
            var current=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
            if (!current || current.ownsInput) return;
            root.afContextWritten="";
            root.uiLog("af_context_reconcile",{pid:owner});
            root.writeAfContext();
        });
    }''')
    s=one(s,'        var sent=root.lastAfContext;', '''        // From the start of PUT the previous cached acknowledgement may
        // no longer match the file, even if a subsequent read times out.
        root.afContextWritten="";
        root.afWriteGeneration++;
        var sent=root.lastAfContext;''')
    s=one(s,'    function writeTelemetry(force) {\n        writeAfContext();','    function writeTelemetry(force) {\n        reconcileAfContext();\n        writeAfContext();')
    return s
def requests(js,qml):
    # The .pragma library state is shared across different QML components.
    keys=sorted(set(re.findall(r'FileRequests\.(?:read|write)\(\s*"([^"]+)"',qml)))
    assert len(keys)==qml.count('FileRequests.read(')+qml.count('FileRequests.write('),keys
    assert 23<=len(keys)<=32
    return one(js,'if (allocated >= 20)',f'if (allocated >= {len(keys)})')
