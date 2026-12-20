"""Read-only check of downloaded per-clip records; never creates acceptance markers."""
from pathlib import Path
import sys,json
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'field-20261215'))
from record_check import audit_take,require,audit

def summarize(d):
    result=audit_take(d)
    if result['status']=='CONTINUOUS':result.update(audit(d))
    m=json.loads((d/'meta.json').read_text())
    require(result['rate']==30,'not 30p')
    notes=[]
    if result['status']!='CONTINUOUS':notes.append(result['status'])
    if any(m.get(k,1)!=0 for k in ['prepare_failure_code','slot_wait_timeout','error','dropped','lost',
            'raw_gap_before_id','raw_gap_after_id','motion_error']):notes.append('native gap, timeout or error')
    cap=m.get('ring_bytes',0)
    if type(cap)!=int or cap not in range(32<<20,129<<20,16<<20):
        notes.append('no valid A5 capacity')
    elif not (0<m['queue_max']<=cap):notes.append('invalid queue measurement')
    elif cap<112<<20:notes.append('insufficient to replay the 619ms field case')
    for key in ['first_drop_callback','last_drop_callback','ring_waits','ring_wait_peak_us']:
        if m.get(key)!=0:notes.append(key+' missing or nonzero')
    if not result.get('afc_human_bookends'):notes.append('AF-C human bookends missing')
    if m['frames']<60:notes.append('does not cover first two seconds')
    # Check the incident window separately. Container time is always constant
    # even when frames never reach the sample table. Do not infer counts from it.
    header,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    window=rows[:2*header['fps']+1]
    steps=[b['source_us']-a['source_us'] for a,b in zip(window,window[1:])]
    if any(b['native_id']!=a['native_id']+1 or b['prepare_rc']!=0
           for a,b in zip(window,window[1:])) or window[0]['prepare_rc']!=0:
        notes.append('source or prepare gap in first two seconds')
    return dict(clip=(d/'clip').read_text().strip().split('/')[-1],continuous=result['status'],
        frames=result['written'],source_span=result['span'],start_intervals=len(steps),
        first_two_seconds_peak_us=max(steps),source_lost=result['missing_before_receive'],
        recorder_lost=result['lost_after_receive'],video_iso=result.get('iso'),
        capacity_MiB=cap/2**20,peak_MiB=round(m['queue_max']/2**20,3),
        pressure_ms=m.get('ring_wait_peak_us',0)/1000,slow_write_ms=m['write_ms_max'],
        first_callback_skipped=m.get('first_drop_callback'),last_callback_skipped=m.get('last_drop_callback'),
        high_iso_filtered=result.get('high_iso_all',False),issues=notes)
def evaluate(paths):
    takes=[summarize(p)for p in paths]
    require(len(set(t['clip']for t in takes))==len(takes),'duplicate take')
    require(len(takes)>=3,'need at least three separate starts')
    problems=[k['clip']for k in takes if k['issues']]
    if not any(t['high_iso_filtered'] for t in takes):problems.append('missing high ISO')
    return dict(takes=takes,flagged=problems,frames=sum(t['frames'] for t in takes),
                stress_seen=any(t['slow_write_ms']>=500 for t in takes),
                scope='Per-take evidence only, not a boot, screen or memory acceptance')
if __name__=='__main__':
    report=evaluate([Path(p)for p in sys.argv[1:]])
    print(json.dumps(report,indent=2))
    if report['flagged']:raise SystemExit(1)
