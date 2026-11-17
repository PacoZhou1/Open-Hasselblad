#!/usr/bin/env python3
"""Produce a separate opt-in diagnostic diff; frozen main.qml is untouched."""
from pathlib import Path
import difflib,hashlib
here=Path(__file__).resolve().parent
original=(here/'main.qml').read_text()
old='''        votDiagnosticSamples.push({t:Date.now(),native:votState,
            sourcePid:publishedSourcePid,context:lastAfContext,
            stock:stockState(),inSession:vm ? vm.inSession : false,
            afStatus:vm ? vm.afStatus : -1,focusPoint:Number(FocusProxy.Camera.focus_point),
            lease:tracker ? tracker.lease : null,
            previewVisible:tracker ? tracker.previewVisible : false,
            displayRegion:tracker ? tracker.displayRegion : null});'''
new='''        var camera=FocusProxy.Camera;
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
            displayRegion:tracker ? tracker.displayRegion : null});'''
if original.count(old)!=1:raise SystemExit('diagnostic anchor not unique')
updated=original.replace(old,new)
changes=[
('''else if (/^votdiag[0-9]+$/.test(cmd)) root.startVotDiagnostics();''',
 '''else if (/^votdiag[0-9]+$/.test(cmd)) root.startVotDiagnostics(cmd);'''),
('''    property double votDiagnosticUntil: 0
    property var votDiagnosticSamples: []''',
 '''    property double votDiagnosticUntil: 0
    property string votDiagnosticToken: ""
    property double votDiagnosticStarted: 0
    property var votDiagnosticSamples: []'''),
('''    function startVotDiagnostics() {
        votDiagnosticSamples=[];
        votDiagnosticEvents=uiEvents.slice(-10);
        votDiagnosticUntil=Date.now()+6000;
    }''',
 '''    function startVotDiagnostics(token) {
        votDiagnosticToken=String(token||"");votDiagnosticStarted=Date.now();
        votDiagnosticSamples=[];
        votDiagnosticEvents=uiEvents.slice(-10);
        votDiagnosticUntil=votDiagnosticStarted+6000;
        // Publish a bounded read-only receipt so the operator can wait until
        // this command was consumed before replacing the mailbox with a tap.
        root.telemetryUntil=Math.max(root.telemetryUntil,votDiagnosticUntil+500);
        root.writeTelemetry(true);
    }'''),
('''        var report={capturedAt:Date.now(),samples:votDiagnosticSamples,events:votDiagnosticEvents};''',
 '''        var report={token:votDiagnosticToken,startedAt:votDiagnosticStarted,capturedAt:Date.now(),samples:votDiagnosticSamples,events:votDiagnosticEvents};'''),
('''        var s = {diagnosticsActive:Date.now()<root.telemetryUntil,fileRequests:FileRequests.stats(),focusPoint: FocusProxy.Camera.focus_point,''',
 '''        var s = {diagnosticsActive:Date.now()<root.telemetryUntil,votDiagnosticToken:root.votDiagnosticToken,
                 votDiagnosticStarted:root.votDiagnosticStarted,votDiagnosticUntil:root.votDiagnosticUntil,
                 fileRequests:FileRequests.stats(),focusPoint: FocusProxy.Camera.focus_point,''')]
for before,after in changes:
    if updated.count(before)!=1:raise SystemExit('diagnostic token anchor not unique: '+before[:60])
    updated=updated.replace(before,after)
(here/'main-votdiag.qml').write_text(updated)
diff=''.join(difflib.unified_diff(original.splitlines(True),updated.splitlines(True),fromfile='a/main.qml',tofile='b/main.qml'))
(here/'votdiag.patch').write_text(diff)
print('main-votdiag.qml',hashlib.sha256(updated.encode()).hexdigest())
print('votdiag.patch',hashlib.sha256(diff.encode()).hexdigest())
