"""Use the same five hardware captures as gaps.py. No sensor access.
Distinguish late no-work threads from sustained frame work. A work-window
budget is not proof of attainable throughput or a prediction of drop count.
"""
from gaps import W,HERE,analyze
import json
import numpy as np
def sample(tag):
    d=W/tag
    base=analyze(tag)
    _,*raw=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    h,*parts=map(json.loads,(d/'priority.jsonl').read_text().splitlines())
    assert len(raw)==len(parts)==h['reserved']==base['received'] and not h['overflow']
    n=len(raw)
    t=np.fromfile(d/'g50.bin',dtype='<i8').reshape(n,14)
    a=np.array([x['arrival_mono_ns']for x in raw],dtype=np.int64)
    b=np.array([x['own_end_mono_ns']for x in raw],dtype=np.int64)
    s=np.array([x['source_us']for x in raw],dtype=np.int64)
    late=a-1000*s
    late=(late-late.min())/1e6
    work=(b-a)/1e6
    pool=(t[:,3]-t[:,2])/1e6
    ok=np.array([x['prepare_rc']==0 for x in raw])
    valid=np.flatnonzero(ok)
    empty_tail=np.zeros(n)
    for k in valid:
        part=parts[k]
        assert part['native_id']==raw[k]['native_id'] and part['callback_index']==k
        rows=np.array(part['part_rows'])
        assert int(rows.sum())==2912
        finish=np.array(part['part_start_us'])+np.array(part['part_us'])
        assert 0<=part['owner_wait_us']<500000
        empty_tail[k]=min(part['owner_wait_us'],int(finish.max()-finish[rows>0].max()))/1000
    missed=np.diff([x['native_id'] for x in raw])-1
    gaps=np.flatnonzero(missed)+1
    assert int(missed.sum())==base['missing_at_callback'] and (not len(gaps) or min(gaps)>=6)
    pre=np.array([max(late[i-6:i])for i in gaps])
    detail={'rate':50,'written':base['written'],'received':n,'span':base['expected'],
        'entry_gaps':len(gaps),'absent_callbacks':int(missed.sum()),'prepare_rejected':int((~ok).sum()),
        'owner_wait_empty_tail_mean_ms':round(float(empty_tail[valid].mean()),4),
        'owner_wait_empty_tail_peak_ms':round(float(empty_tail.max()),3),
        'gaps_after_empty_tail':sum(max(empty_tail[i-3:i])>.1 for i in gaps),
        'peak_lag_ms':round(float(late.max()),2),
        'peak_of_six_before_gap_ms':np.round(np.percentile(pre,[0,25,50,100]),2).tolist() if len(gaps) else [],
        'median_change_on_gap_ms':round(float(np.median(late[gaps]-late[gaps-1])),2) if len(gaps) else None,
        'windows':{}}
    detail['gaps_after_empty_tail']=int(detail['gaps_after_empty_tail'])
    for count in (50,250):
        def window(x):return np.convolve(x,np.ones(count),'valid')/count
        mask=window(ok)>=1
        costs=window(work)
        assert mask.any()
        index=np.argmax(costs*mask)
        high=float(costs[index])
        draw=float(window(pool)[index])
        assert 0<draw<=high
        savings={str(ms):round(100*max(0,high+ms-20)/draw,2)for ms in (0,1,2)}
        detail['windows'][str(count)]=dict(worst_owner_ms=round(high,3),pool_at_worst_owner_ms=round(draw,3),
               pool_work_reduction_pct_by_extra_ms=savings)
    return detail
def run():
    out={'scope':'Prior G50. Clock origin per take is fastest actual callback. Late empty-worker tail is a timing proxy, not a proven speedup. No hardware change.',
         'windows':'50 and 250 consecutive received samples, excluding rejected prepares, not reconstructed missing ones. Peak measured owner duration with a 0/1/2 ms assumed allowance for other work. Budget scenario only.',
         'takes':{}}
    for tag in ('g3mf2','g3stretch','g3afplain','g3aflong','g3day'):
        res=sample(tag);out['takes'][tag]=res
        h=res['windows']['50']
        print(tag,res['entry_gaps'],res['gaps_after_empty_tail'],res['peak_of_six_before_gap_ms'],
              h['worst_owner_ms'],h['pool_work_reduction_pct_by_extra_ms'])
    (HERE/'workload.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
