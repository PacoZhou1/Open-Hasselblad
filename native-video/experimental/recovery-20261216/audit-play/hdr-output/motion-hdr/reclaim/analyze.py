"""Read only the locally provided same-clip C8 recordings; store aggregate metrics."""
import json
from pathlib import Path
import numpy as np
from reclaim import LOCAL,OUT
source=LOCAL/'recovery-20261216/20261216c8'
def read(n):return json.loads((source/(n+'.json')).read_text())
def sequence(tag):
    frames=read(tag+'-speed-moments')
    a,b=frames[0],frames[-1]
    assert all(f['phase']=='playing' and f['source']==a['source'] and f['fps']==30 for f in frames)
    assert all(x['generation']<y['generation'] for x,y in zip(frames,frames[1:]))
    duration=(b['elapsed_ms']-a['elapsed_ms'])/1000
    change=b['generation']-a['generation']
    row=np.array([f['frame_ms']for f in frames])
    return dict(source=Path(a['source']).stem,samples=len(frames),seconds=duration,
        positions=[a['index'],b['index']],source_fps=(b['index']-a['index'])/duration,
        generations=change,generation_rate=change/duration,
        source_skips=b['playback_skipped']-a['playback_skipped'],
        frame_ms={key:dict(zip(['mean','p50','p95'],np.r_[row[:,k].mean(),np.percentile(row[:,k],[50,95])].round(3)))
                 for k,key in enumerate(['prefetch_read','read_wait','decoder','draw_dpc_join','previous_write'])})
def window(x,y):
    a,b=read(x),read(y)
    assert a['hdrEpoch']==b['hdrEpoch']
    m,n=a['hdrMotion'],b['hdrMotion']
    assert m['first']==n['first'] and m['phase']==n['phase']=='playing'
    t=(n['elapsed']-m['elapsed'])/1000;assert t>0
    counts=dict(generation=b['hdrGen']-a['hdrGen'],last_serial_seen=b['hdrSeen']-a['hdrSeen'],
                **{k:n[k]-m[k] for k in ('accepted','loaded','shown','stale')})
    return dict(range=[x,y],seconds=t,counts=counts,fps={k:round(v/t,3) for k,v in counts.items()},
                max_observed_gap_whole_run_ms=n['maxGap'])
if __name__=='__main__':
    result=dict(scope='Offline C8 log snapshots. Serial deltas approximate native output. No panel photometry.',
        native={k:sequence(k)for k in ['sdr','hdr']},
        windows=[window(*v)for v in [('path-open','path-play'),('path-run','path-run2'),
                                    ('hdr-speed-open','hdr-speed-finish')]])
    assert result['native']['sdr']['source']==result['native']['hdr']['source']
    out=json.dumps(result,indent=2)+'\n'
    print(out);(OUT/'c8-analysis.json').write_text(out)
