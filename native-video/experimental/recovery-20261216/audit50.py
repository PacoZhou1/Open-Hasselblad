"""Measure G50 in the explicit no-spatial-NR profile, apart from daily gates."""
import json,re,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'field-20261215'))
from record_check import source_counts
from continuity import extend_ids
def check(d):
    proof=source_counts(d)
    stats=(d/'quality').read_text()
    m=json.loads((d/'meta.json').read_text())
    s=json.loads((d/'saved').read_text())
    assert m['fourcc']=='aprn' and m['fps']==50 and (m['width'],m['height'])==(3888,2912)
    assert s['token']=='GROUP13_MODE21G50_X2V_QA' and s['guard']==1 and s['codec']=='prores_raw'
    assert s['last_clip']==str(Path((d/'clip').read_text().strip()).parent/'.x2v-staging'/Path((d/'clip').read_text().strip()).stem)
    assert proof['all_ids'] and proof['coverage']==proof['received']
    header,*frames=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    assert all(x['prepare_rc']==0 for x in frames)
    n=proof['written']
    assert n==m['frames'] and all(s[k]==n for k in ('seen','copied','harvested','submitted','written'))
    assert all(s[k]==m[k]==0 for k in ('lost','dropped','error'))
    rates=re.findall(r'policy=g50_no_nr_dpc seen=(\d+) active=(\d+) bypass=(\d+) missing=(\d+) video_iso=(\d+):(\d+) repaired=(\d+)',stats)
    assert len(rates)==1
    seen,active,bypass,missing,lo,hi,repair=map(int,rates[0])
    assert seen==n==bypass and active==missing==0 and 0<lo<=hi
    ids=[z['native_id']for z in frames]
    stamps=[z['source_us']for z in frames]
    if header['overflow']:
        extend_ids(d/'g50-ids.bin',header,ids,stamps)
    assert len(ids)==len(stamps)==n
    assert np.all(np.diff(ids)>0) and np.all(np.diff(stamps)>0)
    assert max(abs(np.diff(stamps)-20000*np.diff(ids)))<=500
    summary=re.findall(r'clock samples=(\d+) first=(\d+) last=(\d+) breaks=(\d+) reversals=(\d+) span=(\d+) longest=(\d+)',stats)
    assert len(summary)==1
    count,first,last,breaks,rev,span,longest=map(int,summary[0])
    assert (count,first,last,breaks,rev)==(n,ids[0],ids[-1],proof['events'],0)
    assert span==m['source_span_raw']==s['source_span_raw']==stamps[-1]-stamps[0]
    assert max(np.diff(stamps))==longest
    delay=np.array([x['prepare_elapsed_us']*.001 for x in frames])
    report=dict(**proof,video_iso=[lo,hi],filtered=active,repaired=repair,
                continuous=not proof['missing_before_receive'] and not proof['lost_after_receive'],
                seconds=n/50,source_duration_to_last=span/1e6,
                throughput=round((n-1)*1e6/span,4),peak_source_us=longest,
                native_ids=len(ids),extra_native_ids=header['overflow'],
                preparation_ms=dict(samples=len(frames),mean=round(float(delay.mean()),3),
                p50_p95_p99=np.percentile(delay,[50,95,99]).round(3).tolist()))
    print(d.name,report)
    (d/'verified-g50.json').write_text(json.dumps(report,indent=2)+'\n')
    return report
if __name__=='__main__':
    for path in sys.argv[1:]:check(Path(path))
