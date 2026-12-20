"""Display safety delta. The body/AF paths keep the original supervisory gate."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    if s.count(a)!=1:raise ValueError(a)
    return s.replace(a,b)

def gui(s):
    s=one(s,'    function pollRec() {',(HERE/'clock.inc.qml').read_text()+'\n    function pollRec() {')
    # Set presentation intent before applying a stale packet. Reset on any
    # finalization or owner change; this is independent of user input handling.
    s=one(s,'            modeTransition.observe(v);','            root.followDisplay(v);\n            modeTransition.observe(v);')
    s=one(s,'        confirmedFirst:root.firstCount>0', '''        confirmedProgress:root.displayProof
        confirmedTicks:rec.phase==="recording" && recorder.rawRate>0 && root.clockWritten>0 ?
            (root.clockWritten-1)*(90000/recorder.rawRate) : 0
        confirmedFirst:root.firstCount>0''')
    return s
def overlay(s):
    s=one(s,'    property bool confirmedFirst:false','''    property bool confirmedFirst:false
    property bool confirmedProgress:false
    property real confirmedTicks:0
    readonly property bool tallyFresh:recorder.fresh ||
        (confirmedProgress && recorder.phase==="recording" && confirmedTicks>0)''')
    s=one(s,'recorder.frames > 0)) && recorder.fresh','recorder.frames > 0)) && tallyFresh')
    s=one(s,'|| stopping) && !recorder.fresh','|| stopping) && !tallyFresh')
    return one(s,'Math.floor(recorder.durationTicks / 90000)',
        'Math.floor(Math.max(recorder.durationTicks,confirmedTicks) / 90000)')
def timing(s):
    # Builtin monotonic samples only while starting/recording. Emit a single
    # line for a slow iteration. No new D-Bus/USB jobs or external commands.
    before,body=s.split('while [ ! -f "$PROD/disable" ]; do\n')
    body=one(body,'    cs; LOOP_CS=$CS','''    cs; LOOP_CS=$CS
    io_measure=0
    if [ "$S_ST" = recording ] || [ "$JOB_KIND" = rec ] || [ "$JOB_KIND" = stop ]; then
        io_measure=1; io_marks=''
    fi''')
    for i,key in enumerate(['    # A finished job stays','    watch_system\n','    watch_thermal\n',
                            '    watch_storage\n','    command_in\n','    converge\n','    publish\n']):
        body=one(body,key,'    if [ "$io_measure" = 1 ];then cs; io_marks="$io_marks $((CS-LOOP_CS))";fi\n'+key)
    return before+'while [ ! -f "$PROD/disable" ]; do\n'+one(body,
        '    cs; [ $((CS - LOOP_CS)) -lt 150 ] || log "loop_slow ms=$(( (CS - LOOP_CS) * 10 )) job=$JOB_KIND"',
        '''    cs
    if [ "$io_measure" = 1 ] && [ $((CS - LOOP_CS)) -ge 75 ];then
        log "rec_loop cs=$((CS-LOOP_CS)) cumulative=$io_marks job=$JOB_KIND"
    elif [ $((CS - LOOP_CS)) -ge 150 ]; then log "loop_slow ms=$(( (CS - LOOP_CS) * 10 )) job=$JOB_KIND"; fi''')

def adapt(name,b):
    if name=='main.qml':return gui(b.decode()).encode()
    if name=='FirstReceipt.js':return b+(HERE/'receipt.inc.js').read_bytes()
    if name=='RecordingOverlay.qml':return overlay(b.decode()).encode()
    if name=='supervisor.sh':return timing(b.decode()).encode()
    return b
