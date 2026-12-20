"""Use only the accepted ticket's first written sample until the same
supervisor catches up. Presentation only, never a recording command."""
def tally(s):
    def swap(a,b):
        nonlocal s
        assert s.count(a)==1,a
        s=s.replace(a,b)
    swap('            var incomingPhase = typeof v.phase', '            var previousPhase = phase;\n            var incomingPhase = typeof v.phase')
    swap('    function canShowFirst(epoch){','''    function bridgingFirst(v) {
        return v.phase==="recording" && v.frames===0 && v.mode==="video" &&
               v.session==="up" && v.usb_hold===false && v.backend_ready===true &&
               (v.job_kind==="" || v.job_kind==="rec") && v.codec==="prores_raw" &&
               firstTicket && v.command_id===firstWanted && firstTicket.id===firstWanted &&
               firstTicket.pid===v.source_pid && canShowFirst(firstEpoch)
    }
    function canShowFirst(epoch){''')
    swap('             ["idle","saved","starting","error"].indexOf(rec.phase)>=0 &&',
         '''              (["idle","saved","starting","error"].indexOf(rec.phase)>=0 ||
               (rec.phase==="recording" && rec.frames===0 && firstCount>0 && !!firstTicket)) &&''')
    swap('            else if(root.firstWanted && (incomingPhase==="recording" || incomingPhase==="finalizing" ||',
         '''            else if(root.firstWanted && !root.bridgingFirst(v) &&
                    (previousPhase==="recording" || incomingPhase==="recording" || incomingPhase==="finalizing" || incomingPhase==="error" ||''')
    return s
