"""Align source IDs, ready/failure, ownership and submission waits for G50.
Never equate a timing gap at callback with a confirmed sensor fault."""
from pathlib import Path
import json,re
import numpy as np
HERE=Path(__file__).resolve().parent
W=HERE.parents[2]/'local-verification/remaining-20261214/trial-j'
def analyze(tag):
    d=W/tag
    h,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    m=json.loads((d/'meta.json').read_text())
    state=json.loads((d/'saved.json').read_text())
    f=lambda k:np.array([row[k] for row in rows],np.int64)
    n=len(rows)
    assert h['fps']==m['fps']==50 and m['seen']==h['committed']==h['reserved']==n
    assert h['coverage_partial'] is False and h['overflow']==0 and np.all(f('commit')==1)
    assert np.array_equal(f('callback_index'),np.arange(n))
    ids=f('native_id');ts=f('source_us');step=np.diff(ids)
    assert np.all(step>=1) and np.max(np.abs(np.diff(ts)-20000*step))<500
    expected=int(ids[-1]-ids[0]+1)
    missing=expected-n
    size=int(m['frames'])
    rejected=np.where(f('prepare_rc')!=0)[0]
    assert size==n-len(rejected) and len(rejected)==m['dropped']==m['slot_wait_timeout']
    assert all(state[k]==size for k in ('copied','submitted','harvested','written'))
    assert m['lost']==state['error']==0
    assert len(rejected)<=1
    ar=f('arrival_mono_ns');done=f('own_end_mono_ns')
    lag=((ar-ar[0])-(ts-ts[0])*1000)/1e6
    lag-=np.percentile(lag,1)
    duration=(done-ar)/1e6
    t=np.fromfile(d/'g50.bin','<i8').reshape(n,14)
    good=f('prepare_rc')==0
    assert np.all(t[good,:8]>0) and np.all(t[~good,:8]==0)
    wait=(t[:,8]-t[:,6])/1e6
    assert np.all(wait>=0)
    gaps=np.where(step>1)[0]
    dropped_ids=[]
    for k in gaps:
        dropped_ids.extend(range(int(ids[k])+1,int(ids[k+1])))
    events=[dict(id=i,kind='absent_at_callback') for i in dropped_ids]
    for k in rejected:
        assert f('prepare_rc')[k]==m['prepare_failure_code']==11
        assert m['prepare_failure_stage']==2 and ids[k]==m['prepare_failure_frame_id']
        events.append(dict(id=int(ids[k]),kind='input_slot_timeout',
            occupied_ms=round(float(duration[k]),3),
            max_previous_six_pair_wait_ms=round(float(wait[max(0,k-6):k].max(initial=0)),3)))
    for item in events:item['offset_s']=round((item['id']-int(ids[0]))*0.020,3)
    inner=sum(1 for item in events if 1<=item['offset_s']<expected/50-1)
    assert len(events)==expected-size
    report=re.search(r'seen=(\d+) active=(\d+) bypass=(\d+) missing=(\d+) video_iso=(\d+):(\d+)',(d/'stats').read_text())
    nr=None
    if report:
        nr=dict(zip(['seen','active','bypass','missing','iso_min','iso_max'],map(int,report.groups())))
        assert nr['seen']==size==nr['active']+nr['bypass']+nr['missing']
    return dict(expected=expected,received=n,written=size,missing_at_callback=missing,
        input_timeouts=len(rejected),missing_middle=inner,events=sorted(events,key=lambda x:x['id']),
        filtered_evidence=nr,first_video_iso=m['prepare_ae_video_iso'],
        owner_mean_ms=round(float(duration.mean()),3),
        p99_relative_lag_ms=round(float(np.percentile(lag,99)),3),
        peak_mean_owner_ms={str(w):round(float(np.convolve(duration,np.ones(w)/w,'valid').max()),3) for w in (10,50,100,250)},
        median_release_interval_ms=round(float(np.median(ar[1:]-done[:-1])/1e6),3),
        p99_pool_ms=round(float(np.percentile(t[good,3]-t[good,2],99)/1e6),3))
def main():
    a={tag:analyze(tag) for tag in ('g3mf2','g3stretch','g3afplain','g3aflong','g3day')}
    print({tag:[r['missing_at_callback'],r['input_timeouts'],r['missing_middle'],r['filtered_evidence']] for tag,r in a.items()})
    (HERE/'gaps.json').write_text(json.dumps(a,indent=2)+'\n')
if __name__=='__main__':main()
