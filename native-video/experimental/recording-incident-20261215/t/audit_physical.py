"""Pair real, accepted shutter events with frames and display update, never a synthetic command."""
import re,json
from pathlib import Path
def initial_owner(d,actions,state):
    # While awaiting a person the rotating log can lose the header. In that
    # case the boot, Linux process start time and supervisor must match a
    # separately collected pre-input snapshot. Never join different runs.
    markers=re.findall(r'X2V_CAPTURE owner=(\d+) isolated=1',actions)
    setup=re.findall(r'X2V_RESIDENT setup rc=(\d+)',actions)
    assert 'X2V_CAPTURE_ENTRY refused' not in actions
    if markers or setup:
        assert len(markers)==1 and setup==['0']
        return int(markers[0]),'current_log'
    old=json.loads((d.parent/'before-trim.json').read_text())
    new=json.loads((d/'process.json').read_text())
    assert old['sequence']==1 and old['fullpress']=='1' and old['key']=='0 6 3'
    assert old['owner']==state['source_pid'] and old['supervisor']==state['supervisor_pid']
    assert all(old[k] and old[k]==new[k] for k in ('owner','supervisor','start','boot','loaded'))
    assert new['trimmed'] and old['boot'] and new['start'].isdigit()
    # 'fullpress' is a Boolean route flag. 'shutter' is the monotonic counter.
    assert new['fullpress']=='1'
    edges=[int(i) for i in re.findall(r'X2V_RESIDENT shutter press=(\d+) \(forwarded\)',actions)]
    assert edges and edges==list(range(1,int(new['shutter'])+1))
    marker=old['marker']
    assert re.findall(r'X2V_CAPTURE owner=(\d+) isolated=1',marker)==[str(old['owner'])]
    assert re.findall(r'X2V_RESIDENT setup rc=(\d+)',marker)==['0']
    assert 'refused' not in marker and 'shutter press=' not in marker
    return old['owner'],'same_boot_process_before_rotation'

def analyse(d):
    ui=json.loads((d/'screen.json').read_text())
    sess=(d/'session').read_text()
    actions=(d/'actions').read_text()
    state=json.loads((d/'state.json').read_text())
    pid,owner_evidence=initial_owner(d,actions,state)
    assert 'rec_refused' not in sess and 'DRIVE_GUARD_LOST' not in (d/'watch').read_text()
    events=ui['events']
    presses=[(i,e) for i,e in enumerate(events) if e['e']=='shutter' and e['d'].get('accepted') and e['d'].get('source')=='forwarded']
    clocks=re.findall(r'X2V_QUALITY clock samples=(\d+) first=(\d+) last=(\d+) breaks=(\d+) reversals=(\d+) span=(\d+) longest=(\d+)',(d/'clocks').read_text())
    files=re.findall(r'job_end stop rc=0 out=/mnt/media_rw/ssd/X2V_RAW/(X2V_PRR_[0-9_]+).mov',(d/'supervisor.log').read_text())
    assert clocks and len(files)==len(clocks) and len(presses)==2*len(files)
    assert len(re.findall('X2V_RESIDENT shutter press=',actions))==len(presses)
    assert len(re.findall('record_ack seq=',sess))==len(files)
    result=[]
    for i,name in enumerate(files):
        (a,press),(b,stop)=presses[i*2:i*2+2]
        shots=events[a:b]
        frames,first,last,gaps,backward,span,longest=map(int,clocks[i])
        meta=json.loads((d/(name+'.json')).read_text())
        assert frames==last-first+1==meta['frames']==meta['seen']
        assert gaps==backward==meta['lost']==meta['dropped']==meta['error']==0
        assert span==meta['source_span_raw'] and abs(longest-1e6/meta['fps'])<600
        swaps=[e for e in shots if e['e']=='first_red_swap']
        assert len(swaps)==1
        red=swaps[0]['t']
        assert any(e['e']=='rec_response' and e['d']['phase']=='recording' for e in shots)
        assert not any(e['e']=='phase' and e['d']['phase']=='starting' and e['t']>red for e in shots)
        result.append(dict(fps=meta['fps'],frames=frames,source_first=first,source_last=last,
            actual_s=round(frames/meta['fps'],3),missing=0,write_peak_ms=meta['write_ms_max'],
            accepted_to_red_ms=red-press['t'],press_to_stop_ms=stop['t']-press['t']))
    assert ui['nativeShutter'] and ui['keyOverride']==ui['inputRoute']==3
    assert state['mode']=='video' and state['phase']=='saved' and state['source_pid']==pid
    out=dict(physical=True,source='body forwarded full-press; device test + UI timestamps, not external screen capture',
             one_recorder=True,owner_evidence=owner_evidence,retained_video=True,takes=result)
    (d/'audit.json').write_text(json.dumps(out,indent=2)+'\n')
    return out
if __name__=='__main__':
    import sys
    print(analyse(Path(sys.argv[1])))
