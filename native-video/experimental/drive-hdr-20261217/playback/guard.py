"""Single-use C9 playback guard for a separately armed trial. No I/O at import."""
import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
PINS = {
    'C2HdrWindow.qml':'af3823d491219c3a022394127eff6e841f5bb9ba4217ff2249f97cc82077010e',
    'C2Surface.qml':'80452be0c36a06e7f3b5078921e2551aba9d48a8efb25376fa91c3566389d898',
    'PrrFrameSurface.qml':'2a3b3d9d28bde428e90317bde8ae5bb30a81fd1f3c68b33dcde9258871a93bc1',
    'main.qml':'cf72f4608825010fee8100b43c433b04a9045522da0ef5b5bf09f71956f26d26',
}
TRIAL_END = '''        onTrialEnded: function(reason) {
            root.hdrTrial=false;
            root.hdrReadback=false;
        }'''


def one(text, original, change):
    if text.count(original) != 1:
        raise ValueError('C9 anchor mismatch: ' + repr(original))
    return text.replace(original, change)


def controller(s):
    anchor = '    property bool owned: false'
    s = one(s, anchor, anchor + '\n' + (HERE/'Gate.inc').read_text())
    s = one(s, '        if (!v) {', '''        if (spent || exiting || !active) { discard(v); return; }
        if (!v) {''')
    s = one(s, '        if (!job) return;', '''        if (!job || spent || exiting || !active) return;
        firstPair.stop();''')
    s = one(s, '        if (!view.ready && !view.canWarm) return;',
            '        if (!view.canRequest() || (!view.ready && !view.canWarm)) return;')
    s = one(s, '        if (!job && !view && !owned && (!fenced || draining)) return;', '''        if (spent || exiting) return;
        if (!job && !view && !owned && (!fenced || draining)) {
            if (armSession>=0) disarm(reason);
            return;
        }
        exiting=true;''')
    s = one(s, '        } else if (!draining) finish();', '''        } else if (!draining) finish();
        disarm(reason);
        exiting=false;''')
    return s

def surface(s):
    anchor = '    property bool revealed:false'
    s = one(s, anchor, (HERE/'Cadence.inc').read_text() + anchor)
    s = one(s, '        loading.stop();\n        age.stop();', '''        loading.stop();
        pulse.stop();
        age.stop();''')
    s = one(s, '        dropQueued();\n        queue={packet:v,accepted:Date.now()};',
            '        if (queue) ++replacements;\n        dropQueued();\n        queue={packet:v,accepted:Date.now()};')
    s = one(s, '    function loadNext() {', '    function loadNext(forced) {')
    s = one(s, '        var q=queue;', '''        var q=queue;
        if (!forced && !!front && q.packet.motion===true && front.packet.motion===true &&
            front.packet.serial!==lastPresent && control.aligned(front.packet)) {
            // Let a ready front reach one swap before spending another decode.
            // Do not keep a clock running during ordinary paced playback.
            if (!pulse.running) {
                ++paced;
                pulse.interval=Math.min(20,Math.max(5,Math.round(cadenceMs*0.45)));
                pulse.start();
            }
            return;
        }
        pulse.stop();''')
    s = one(s, '        var v=slot.packet, delay=Date.now()-slot.accepted;', '''        if (revealed && !tableReady) return;
        var v=slot.packet, delay=Date.now()-slot.accepted;''')
    s = one(s, '        ++submittedCount;', '''        ++submittedCount;
        watchMotion(Date.now());''')
    s = one(s, '            if (tableReady) requestUpdate();', '''            if (tableReady) {
                if (pending && pending.loaded) commitPair(pending);
                requestUpdate();
            }''')
    s = one(s, '            motionCount:s.count,elapsed:s.last-s.first,first:s.firstIndex,last:s.lastIndex,',
            '''            motionCount:s.count,elapsed:s.last-s.first,first:s.firstIndex,last:s.lastIndex,
            segments:segments,flowMs:playMs,flowSteps:transitions,flowMaxMs:normalPeakMs,
            paced:paced,replaced:replacements,tableOnly:tableOnly,tableVersion:landedUrl,''')
    i = s.index('        if (!fresh || !front ||')
    j = s.index('        if (swaps===1)', i)
    s = s[:i] + '''        if (!front || !loaded || front.invalid || !ready) return;
        if (revealed && lastPresent===front.packet.serial && control.sameClip(front.packet)) {
            if (handover.running || landedUrl!==targetUrl || landedHead!==Constants.panelHeadRoom) {
                ++tableOnly;
                confirmTable();
            }
            return;
        }
        if (!fresh || (snap.motion===true && Date.now()-front.accepted>180)) return;
        ++swaps;
        presented();
        confirmTable();
        if (queue && !pending) Qt.callLater(flushQueued);
''' + s[j:]
    return s


def producer(s):
    s = one(s, '    signal hdrPair(var snapshot)', '''    signal hdrPair(var snapshot)
    signal staticProof(var state)''')
    s = one(s, '        if(!motionSeen)return;', '        if(!motionEnabled || !motionSeen)return;')
    s = one(s, '        if (st.hdrSerial) acceptHdr(st);', '''        if (st.hdrSerial) {
            if (motionEnabled && (phase==="paused" || phase==="ended")) staticProof(st);
            acceptHdr(st);
        }''')
    s = one(s, '        hdrSeen=serial;', '''        hdrSeen=serial;
        if (!motionEnabled) { releaseHdr(serial); return; }''')
    return s


def main(s):
    marker = '        diagnostic: (root.hdrReadback)'
    s = one(s, marker, marker + '\n' + TRIAL_END)
    s = one(s, '                            if (!playbackController.active) {\n                                root.hdrReadback=',
            '                            if (!playbackController.active && !videoHdr.fenced && !videoHdr.draining) {\n                                root.hdrReadback=')
    return s


TRANSFORMS = {'C2HdrWindow.qml':controller, 'C2Surface.qml':surface,
              'PrrFrameSurface.qml':producer, 'main.qml':main}


def build(name, c9bytes):
    """Apply after C9, before packaging. Non-target files pass through verbatim."""
    if name not in TRANSFORMS:
        return c9bytes
    if hashlib.sha256(c9bytes).hexdigest()!=PINS[name]:
        raise ValueError('Unexpected C9 input: '+name)
    return TRANSFORMS[name](c9bytes.decode()).encode()


def apply(files, gui='', *, trial=False):
    """Return a new mapping. This helper never writes a package or enables HDR."""
    if not trial:
        return dict(files)
    prefix = gui.rstrip('/')+'/' if gui else ''
    return {**files, **{prefix+k:build(k, files[prefix+k]) for k in TRANSFORMS}}

