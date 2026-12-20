"""Use native positive write counts for the tally, independent of controls."""
from pathlib import Path
HERE=Path(__file__).resolve().parent

def gui(k,s,one):
    if k=='RecordingOverlay.qml':
        return one(s,'    readonly property bool recording: recorder.phase === "recording" && recorder.frames > 0 && recorder.fresh',
             '''    property bool confirmedFirst:false
    readonly property bool recording: (confirmedFirst ||
        (recorder.phase === "recording" && recorder.frames > 0)) && recorder.fresh''')
    if k!='main.qml':return s
    s=one(s,'import "FileRequests.js" as FileRequests','import "FileRequests.js" as FileRequests\nimport "FirstReceipt.js" as FirstReceipt')
    s=one(s,'    function pollRec() {',(HERE/'early.inc').read_text()+'    function pollRec() {')
    s=one(s,'        var id = Date.now() + "-" + (++cmdCount);',
          '''        var id = Date.now() + "-" + (++cmdCount);
        if(name==="start") root.watchFirst(id)
        else if(name==="video_off") root.endFirst()''')
    s=one(s,'            phase = incomingPhase;', '''            phase = incomingPhase;
            if(incomingPhase==="starting" && v.job_kind==="rec" && v.codec==="prores_raw")
                root.watchFirst(String(v.command_id))
            else if(root.firstWanted && (incomingPhase==="recording" || incomingPhase==="finalizing" ||
                    String(v.command_id)===root.firstWanted || !root.canShowFirst(root.firstEpoch)))
                root.endFirst()''')
    return one(s,'        id: recordingOverlay','''        id: recordingOverlay
        confirmedFirst:root.firstCount>0 && root.canShowFirst(root.firstEpoch)
        onRecordingChanged:root.firstPaint=recording''')

def supervisor(s,one):
    k='    log "record_command seq=$s"'
    return one(s,k,k+r'''
    # This ticket authorizes no action. A partial or old line is discarded.
    printf '%s %s %s %s\n' "$CMD_ID" "$START_SOURCE" "$s" "$d" > "$RUN/prr.ticket" || :''')
