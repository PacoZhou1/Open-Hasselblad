"""Independent C8-only candidate. One foreground handoff per playback session."""
import importlib.util
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('_c8_standby',HERE/'steady.py')
standby=importlib.util.module_from_spec(spec)
spec.loader.exec_module(standby)
one=standby.one


def controller(s):
    s=one(s,'    property bool owned: false','''    property bool owned: false
    property int attemptedSession:-1
    property string attemptedSource:""
    property int layerChanges:0
    property int entries:0
    onShowingChanged: {
        ++layerChanges;
        if(showing) ++entries;
        note(showing?"foreground-hdr":"foreground-sdr");
    }''')
    i=s.index('    readonly property bool showing:')
    j=s.index('    Binding {',i)
    s=s[:i]+'''    // Do not bind the foreground to per-frame freshness or an Image loading flag.
    readonly property bool showing: owned && !!view && view.revealed && !view.retired
'''+s[j:]
    s=one(s,'            active:active,allowed:allowed,safe:pageOK,owned:owned,showing:showing,',
        '''            active:active,allowed:allowed,safe:pageOK,owned:owned,showing:showing,
            changes:layerChanges,entries:entries,''')
    s=one(s,'        lastSerial=v.serial;', '''        lastSerial=v.serial;
        if (!view && attemptedSession===v.sessionId && attemptedSource===v.source) {
            discard(v);
            return;
        }''')
    s=one(s,'        ++gateEpoch;', '''        attemptedSource=job.source;
        attemptedSession=job.sessionId;
        entries=0;layerChanges=0;
        ++gateEpoch;''')
    # A new packet while the fence is detaching belongs to the first grant.
    s=one(s,'if (!view && attemptedSession===','if (!view && !settling && attemptedSession===')
    return s


def surface(s):
    i=s.index('    function resetPairs()')
    j=s.index('    Timer {\n        id:loading',i)
    s=s[:i]+(HERE/'Hold.inc').read_text().replace('function keepPresented','function enterGap')+s[j:]
    s=one(s,'''        if ((front && !control.aligned(front.packet)) ||
            (pending && !control.aligned(pending.packet))) enterGap("discontinuity");''',
        '''        if ((pending && !control.aligned(pending.packet)) ||
            (!pending && !gap.running && front && !control.aligned(front.packet)))
            enterGap("discontinuity");''')
    s=one(s,'        if (!confirmed) {confirmed=true;gap.stop();}', '''        if (gap.running) {
            ++resumedCount;
            longestGap=Math.max(longestGap,Date.now()-gapStart);
            gap.stop();
        }
        confirmed=true;
        if (!revealed) revealed=true;''')
    s=one(s,'visible: surface.ready && surface.fresh', '''visible: surface.revealed || (surface.ready && surface.loaded)
            onVisibleChanged: if (surface.revealed && !surface.retired) ++surface.effectChanges''')
    s=one(s,'    onVisibleChanged: if(visible && !retired)Qt.callLater(focusCheck)',
        '''    onVisibleChanged: {
        if (visible && !retired) Qt.callLater(focusCheck);
        if (revealed && !retired) {
            ++sceneChanges;
            if (!visible && control && control.owned) Qt.callLater(checkExposed);
        }
    }
    function checkExposed() {
        if (!retired && !visible && control && control.owned) control.leave("window-hidden");
    }''')
    s=one(s,'            age:lastAge,phase:lastPhase,maxGap:s.maxGap,miss:s.miss,rewind:s.rewind,',
        '''            age:lastAge,phase:lastPhase,maxGap:s.maxGap,miss:s.miss,rewind:s.rewind,
            ageNow:front?Date.now()-front.accepted:-1,
            frontDelta:front&&producer?producer.lastGeneration-front.packet.generation:-1,
            expired:expiredCount,grace:graceCount,bridged:resumedCount,longestWait:longestGap,
            activeGap:gap.running,showingChanges:control.layerChanges,windowChanges:sceneChanges,
            effectChanges:effectChanges,confirmed:confirmed,fresh:fresh,''')
    return s


def build(name,c8bytes):
    if name=='main.qml':
        return standby.main(c8bytes.decode()).encode()
    if name=='C2HdrWindow.qml':return controller(c8bytes.decode()).encode()
    if name=='C2Surface.qml':return surface(c8bytes.decode()).encode()
    return c8bytes
