"""Judge native cadence, completeness, delivery, encoder timing and clip separately."""
from pathlib import Path
import numpy as np
import json,sys
D=Path(__file__).resolve().parents[3]/'local-verification/full50-20261214'
def stats(xs):
    x=np.asarray(xs)
    return [round(float(k),3) for k in (np.mean(x),*np.percentile(x,[50,95,99,100]))] if x.size else None
def analyze(d):
    header,*frames=map(json.loads,(d/'frame-evidence.jsonl').read_text().splitlines())
    meta=json.loads((d/'meta.json').read_text())
    status=json.loads((d/'saved.json').read_text())
    n=len(frames)
    assert header['fps']==meta['fps']==50 and header['pid']>1 and n>=2
    assert meta['fourcc']=='aprn' and (meta['width'],meta['height'])==(3888,2912)
    def field(k):return np.asarray([f[k] for f in frames],dtype=np.int64)
    source=field('source_us')
    offset=(source-source[0])/1e6
    delta=np.diff(source)
    ids=field('native_id')
    step=np.diff(ids)
    arrivals=field('arrival_mono_ns')
    flag=field('flags')
    ok=((flag>>8)==4)&(field('prepare_rc')==0)&((flag&1)!=0)
    badgap=(step!=1)|(np.abs(delta-20000)>500)
    loss=np.where(~ok | np.r_[False,badgap])[0]
    real=(source[-1]-source[0]+20000)/1e6
    if header['coverage_partial']: real=(meta['source_span_raw']+20000)/1e6
    timeline=meta['frames']/50
    elapsed=(header['recording_disable_after_ns']-header['recording_enable_before_ns'])/1e9
    metrics={k:meta[k] for k in 'seen frames dropped lost bytes source_span_raw queue_max write_ms_max slot_wait_count slot_wait_max_us slot_wait_timeout gain_missing_frames gain_first gain_last error'.split()}
    pipeline={k:status.get(k) for k in 'seen copied submitted harvested written dropped lost error'.split()}
    coverage=(not header['coverage_partial'] and header['committed']==header['reserved']==n==meta['seen'] and
              np.all(field('commit')==1) and np.array_equal(field('callback_index'),np.arange(n)))
    stages={}
    times=np.fromfile(d/'g50.bin',dtype='<u8').reshape(n,-1)
    assert times.shape[1] in (8,14)
    if times.shape[1]==14:
        for i,b,k in [(6,8,'pair_wait'),(8,9,'sync'),(9,10,'hal'),(11,12,'sync_cpu'),(12,13,'hal_cpu')]:
            v=times[:,b].astype(np.int64)-times[:,i].astype(np.int64)
            stages[k]=stats(v[(v>=0)&(times[:,i]>0)]/1e6)
    times=np.column_stack((arrivals,times)).astype(np.int64)
    for i,k in enumerate('slot map black pool dpc finish queue submit'.split()):
        v=times[:,i+1]-times[:,i]
        stages[k]=stats(v[(v>=0)&(times[:,i]>0)]/1e6)
    stages['prepare']=stats(field('prepare_elapsed_us')[ok]/1000)
    lags=((arrivals-arrivals[0])-(source-source[0])*1000)/1e6
    stages['relative_callback_lag']=stats(lags)
    verdict=bool(coverage and not loss.size and abs(real-timeline)<.005 and abs(elapsed-real)<.08
       and not meta['error'] and not meta['dropped'] and not meta['lost'] and meta['frames']==n and
       all(pipeline[k]==n for k in ['seen','copied','submitted','harvested','written']))
    s=dict(name=(d/'clip').read_text().strip(),coverage=bool(coverage),timing_pass=verdict,metrics=metrics,stages_ms_avg_p50_p95_p99_max=stages,
           pipeline=pipeline,gate_s=round(elapsed,5),source_span_s=round(real,5),file_s=timeline,
           actual_throughput=round(meta['frames']/real,4),estimated_source_periods=round(real*50),id_span_inclusive=int(ids[-1]-ids[0]+1),
           source_fps_by_id=round((int(ids[-1]-ids[0]))*1e6/(int(source[-1]-source[0])),5),
           callbacks=n,gap_count=int(badgap.sum()),skipped_id=int(np.maximum(0,step-1).sum()),nonmonotone=int((step<1).sum()),
           source_deltas_us=stats(delta),n_bad_by_start_middle_end=[int(np.sum(c[loss])) for c in [offset<1,(offset>=1)&(offset<real-1),offset>=real-1]],
           bad_indices=loss.tolist())
    (d/'assessment.json').write_text(json.dumps(s,indent=2))
    print(json.dumps({k:v for k,v in s.items() if k!='bad_indices'}))
    return s
if __name__=='__main__':
    analyze(D/sys.argv[1])
