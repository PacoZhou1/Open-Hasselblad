"""Break down command-to-ready performance and actual startup control pacing.
Each capture is scored once, no minimum-time cherry picking.
"""
from pathlib import Path
from decimal import Decimal
from statistics import median
import json,re
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215'
def lines(p):
    return [(int(Decimal(t)*1000),name) for t,name in re.findall(r'^(\d+\.\d+)\s+([^\n]+)$',p.read_text(),re.M)]
def steps(seq):
    deltas=[(k,b-a) for (a,_),(b,k) in zip(seq,seq[1:])]
    assert all(v>=0 for _,v in deltas) and len(dict(deltas))==len(deltas)
    assert sum(v for _,v in deltas)==seq[-1][0]-seq[0][0]
    return dict(deltas)
def run(tag,fps):
    d=J/tag/'acceptance'
    track=lines(d/'qa-events')
    i,=[n for n,(t,line) in enumerate(track) if line=='up '+str(fps)]
    a,b,c,e=track[i-1:i+3]
    assert a[1]=='video_on' and c[1]=='start' and e[1]=='confirmed '+str(fps)
    shot=lines(d/str(fps)/'session')
    def find(prefix,idx=None):
        vals=[t for t,line in shot if line.startswith(prefix)]
        if idx!=None:assert len(vals)==2;return vals[idx]
        t,=vals
        return t
    entering=steps([a,(find('s9_preflight'),'dispatch'),
        (find('enter gui_mode='),'preflight_and_setup'),
        (find('s9_pref_safe'),'stock_state'),
        (find('op set_live_view false',0),'photo_quiet_request'),
        (find('s9_stock_quiet'),'photo_quiet_check'),
        (find('stock_stopped'),'photo_process_stop'),
        (find('owned_service'),'video_spawn'),
        (find('owned_ready'),'video_service_ready'),
        (find('s9_already_warm'),'focus_and_preferences'),
        (find('op set_live_view false',1),'owned_still_quiet_request'),
        (find('s9_still_finished'),'owned_still_quiet_check'),
        (find('video_keys_guard_armed'),'drive_and_shutter'),
        (find('s9_graph_ready'),'select_stream'),
        (find('s9_prep_ack'),'warm_ack'),
        (find('s9_colour'),'colour_ready'),
        (find('enter_ok'),'verify_and_af'),
        (b[0],'observed_ready')])
    start=steps([c,(find('record_guard_begin'),'dispatch'),
        (find('record_guard_pass'),'parallel_path_and_shutter'),
        (find('record_command'),'queue_command'),
        (find('record_ack'),'record_reply'),
        (e[0],'outer_confirmation')])
    return dict(phase=tag,rate=fps,entry=entering,record=start)
if __name__=='__main__':
    samples=[run(k,f) for k in 'vwxyz' if (J/k/'acceptance/30/meta.json').exists() for f in (24,25,30)]
    result={'scope':'Milliseconds from ordered uptime events; includes scheduling and polling, not isolated call duration. Timings alone never qualify a capture as complete.',
        'runs':samples}
    for key in ('entry','record'):
        result[key]={label:median(s[key][label] for s in samples) for label in samples[0][key]}
        print(key,sorted(result[key].items(),key=lambda kv:-kv[1])[:7])
    (HERE/'stages.json').write_text(json.dumps(result,indent=2)+'\n')
