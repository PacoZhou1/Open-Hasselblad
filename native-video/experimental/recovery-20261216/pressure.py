"""What pressure preceded each missing 50p frame? Read-only analysis of owned captures.
A gap in source IDs at first receipt does not prove the sensor lost data.
Budgets below cover observed callbacks, not speculative reconstructed samples.
"""
from pathlib import Path
import json,sys
import numpy as np
HERE=Path(__file__).resolve().parent
E=HERE.parents[2]/'local-verification/recovery-20261216'
sys.path.insert(0,str(HERE.parent/'field-20261215'))
from record_check import source_counts

def q(x):
    return np.percentile(x,[50,95,99,100]).round(3).tolist() if len(x) else []
def load(d):
    m=json.loads((d/'meta.json').read_text())
    r=source_counts(d)
    assert r['all_ids'] and r['coverage']==m['seen'] and r['rate']==50
    h,*fr=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    def f(name):return np.array([a[name]for a in fr],'i8')
    ids=f('native_id');ts=f('source_us')
    assert np.all(np.diff(ids)>=1) and np.max(abs(np.diff(ts)-20000*np.diff(ids)))<500
    n=len(fr)
    clocks=np.fromfile(d/'g50.bin','<i8').reshape(n,14)
    ok=f('prepare_rc')==0
    assert np.all(clocks[ok,:8]>0) and np.all(clocks[~ok,:8]==0)
    assert int(sum(~ok))==m['slot_wait_timeout']==r['lost_after_receive']
    arr=f('arrival_mono_ns')
    lag=arr/1e6-ts/1e3
    lag-=lag.min()
    wall=(f('own_end_mono_ns')-arr)/1e6
    phase=np.diff(clocks[:,:6],axis=1)/1e6
    slot=np.where(ok,(clocks[:,0]-arr)/1e6,wall)
    pair=(clocks[:,8]-clocks[:,6])/1e6
    assert min(pair)>=0 and min(wall)>0
    return m,r,ids,lag,wall,phase[:,2],slot,pair,ok

def analyze(d):
    m,r,ids,lag,wall,pool,slot,pair,ok=load(d)
    gaps=np.where(np.diff(ids)>1)[0]
    drops=np.where(~ok)[0]
    events=[]
    for i,kind in sorted([(k,'pre')for k in gaps]+[(k,'slot')for k in drops]):
        for j in (range(ids[i]+1,ids[i+1]) if kind=='pre' else [ids[i]]):
            ix=slice(max(0,i-7),i+1)
            events.append(dict(kind=kind,id=int(j),s=round((int(j)-int(ids[0]))*.02,3),
                        middle=bool(ids[0]+50<=j<=ids[-1]-50),lag_ms=round(float(lag[i]),3),
                        previous_max_slot_ms=round(float(max(slot[ix])),3),
                        previous_max_pair_ms=round(float(max(pair[ix])),3),
                        previous_pool_ms=round(float(pool[ix].mean()),3)))
    assert len(events)==r['span']-r['written']
    stress={}
    for span in (8,25,50,100):
        def roll(x):return np.convolve(x,np.ones(span)/span,'valid')
        has_work=roll(ok.astype(float))>.99999
        # Drop windows with a hidden source gap or an unsuccessful frame.
        exact=has_work & (ids[span-1:]-ids[:len(ids)-span+1]==span-1)
        if not any(exact):continue
        observed=roll(wall)[exact]
        no_wait=roll(wall-slot)[exact]
        work=roll(pool)[exact]
        extra=1.0
        need=np.maximum(0,(no_wait+extra-20.)/work)*100
        stress[span]=dict(windows=len(need),mean_observed_ms=q(observed),without_slot_ms=q(no_wait),
            predicted_over_budget=int(sum(no_wait+extra>20)),pool_savings_percent=q(need))
    return dict(source=r,write_peak_ms=m['write_ms_max'],queue_peak_mib=round(m['queue_max']/1048576,3),
        pool_ms=q(pool[ok]),preparation_ms=q(wall[ok]),pair_ms=q(pair[ok]),lag_ms=q(lag),
        delivery_mib_s=round(m['bytes']/(m['source_span_raw']/1e6+.02)/1048576,2),
        dropped_in_middle=sum(x['middle'] for x in events),
        gaps_with_preceding_slot_wait=sum(x['kind']=='pre' and x['previous_max_slot_ms']>=1 for x in events),
        windows=stress,events=events)
def main():
    result={}
    for p in sorted((E/'device').glob('20261216a[3-9]/50-*/g50.bin')):
        d=p.parent
        if 'no_nr_dpc' not in (d/'quality').read_text():continue
        row=analyze(d)
        key=d.parent.name[-2:]+'/'+d.name
        result[key]=row
        print(key, row['delivery_mib_s'],row['source']['missing_before_receive'],row['gaps_with_preceding_slot_wait'],
              row['source']['lost_after_receive'],row['dropped_in_middle'],row['windows'].get(50,{}).get('pool_savings_percent'))
    (E/'pressure.json').write_text(json.dumps(dict(scope='p50/p95/p99/worst for intact runs. Estimate with 1 ms other work, not camera performance prediction.',takes=result),indent=2)+'\n')
if __name__=='__main__':main()
