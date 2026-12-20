"""Bound callback ownership using real IDs. Never extrapolate host speed to camera."""
import numpy as np,json,sys
from ui_stage import HERE,WORK
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
import gaps,workload
gaps.W=workload.W=WORK/'50'
def report(take):
    p=gaps.W/take
    ids=gaps.analyze(take)
    summary=workload.sample(take)
    def rows(f):return [json.loads(x) for x in (p/f).read_text().splitlines()[1:]]
    pri=rows('priority.jsonl')
    frames=rows('frames.jsonl')
    assert len(pri)==len(frames)
    assert all(a['native_id']==b['native_id'] for a,b in zip(pri,frames))
    wait=np.array([a['owner_wait_us']for a in pri])/1e3
    a=np.array([f['arrival_mono_ns']for f in frames])
    b=np.array([f['own_end_mono_ns']for f in frames])
    t=np.fromfile(p/'g50.bin','<i8').reshape(len(frames),14)
    phase=np.diff(t[:,:6],axis=1)/1e6
    assert (phase>=0).all()
    clock=(b-a)/1e6
    pool=phase[:,2]
    assert (clock>=pool).all()
    def avg(x):return round(float(np.mean(x)),4)
    trace=(p/'quality').read_text().splitlines()
    prefix=f"X2V_QUALITY clock samples={len(frames)} first={frames[0]['native_id']} last={frames[-1]['native_id']} "
    events={l for k,l in enumerate(trace)if k>0 and trace[k-1].startswith(prefix) and 'X2V_QUALITY v' in l}
    assert len(events)==1
    detail=events.pop()
    assert f"seen={len(frames)} active={len(frames)} bypass=0 missing=0" in detail
    report={'take':take,'quality':detail,
        'span':ids['expected'],'written':ids['written'],'missing_after_first_before_last_second':ids['missing_middle'],
        'input_timeouts':ids['input_timeouts'],'missing_at_callback':ids['missing_at_callback'],
        'owner_ms':avg(clock),'pool_ms':avg(pool),'sync_ms':avg(phase[:,0]),'analyze_ms':avg(phase[:,1]),
        'all_wait_ms':avg(wait),'optimistic_owner_without_wait_ms':avg(clock-wait),
        'empty_wait_ms':summary['owner_wait_empty_tail_mean_ms'],
        'optimistic_without_empty_ms':round(avg(clock)-summary['owner_wait_empty_tail_mean_ms'],4),
        'measured':summary['windows']}
    print(take,report['owner_ms'], report['empty_wait_ms'],report['optimistic_owner_without_wait_ms'])
    return report
if __name__=='__main__':
    result={t:report(t) for t in ['first','low']}
    (WORK/'50/pressure.json').write_text(json.dumps(result,indent=2)+'\n')
