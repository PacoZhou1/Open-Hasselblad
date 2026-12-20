"""Join queue, native and encoder history by frame. No device access."""
from pathlib import Path
from statistics import median
import json,sys,math
HERE=Path(__file__).resolve().parent
W=HERE.parents[2]/'local-verification/remaining-20261214/trial-j'
def data(name):return json.loads(name.read_text())
def timeline(name):
    z=W/name
    h,*f=map(json.loads,(z/'frames.jsonl').read_text().splitlines())
    a,*pr=map(json.loads,(z/'priority.jsonl').read_text().splitlines())
    t=data(z/'meta.json')
    v=data(z/'verdict.json')
    assert len(f)==h['committed']==a['reserved']==len(pr)==t['seen']
    assert h['pid']==a['pid'] and h['clip']==a['clip']
    assert h['fps']==t['fps']
    assert not h['overflow'] and not a['overflow'] and not h['coverage_partial']
    assert all(p['native_id']==q['native_id'] and p['source_us']==q['source_us'] and
               p['callback_index']==q['callback_index']==i and p['commit']==q['commit']==1
               for i,(p,q) in enumerate(zip(f,pr)))
    assert not a['read_failed'] and not a['apply_failed'] and a['applied']==a['restored']
    assert not a['restore_failed'] and not a['conflicts']
    budget=1.e6/h['fps']
    def stats(values):
        vals=sorted(values)
        return [round(float(k)/1000,2) for k in [median(vals),vals[math.ceil(len(vals)*.99)-1],max(vals)]]
    cost=[p['prepare_elapsed_us'] for p in f]
    owner=[p['owner_wait_us'] for p in pr]
    lag=[(p['arrival_mono_ns']-f[0]['arrival_mono_ns'])/1000-(p['source_us']-f[0]['source_us']) for p in f]
    gaps=[]
    for i,p in enumerate(f[1:],1):
        jump=p['native_id']-f[i-1]['native_id']
        if jump==1 and abs((p['source_us']-f[i-1]['source_us'])/budget-1)<.4:continue
        begin=max(0,i-5)
        gaps.append(dict(index=i,missing=jump-1,
            time_s=round((p['source_us']-f[0]['source_us'])/1.e6,3),
            previous_ms=[round(t/1000,2) for t in cost[begin:i]],
            relative_lag_ms=[round(t/1000,2) for t in lag[begin:i+1]]))
    return dict(fps=h['fps'],samples=len(f),recorded=v['recorded'],expected=v['expected'],
                boost=a['boost_enabled'],priority_pairs=a['restored'],prepare_ms=stats(cost),
                over_period=sum(t>budget for t in cost),
                owner_wait_ms=stats(owner),slowest_lane_ms=stats([max(p['part_us']) for p in pr]),
                gaps=gaps,continuous=v['continuous'])
if __name__=='__main__':
    for tag in sys.argv[1:]:print(tag,json.dumps(timeline(tag)))
