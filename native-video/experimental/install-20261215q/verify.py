"""Judge saved clips from raw ID/cadence, capture status and MOV atoms."""
from pathlib import Path
import sys, json, re, statistics
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'full50-20261214'))
from atoms import parse
def check(d,rate):
    data=lambda f:json.loads((d/f).read_text())
    m=data('meta.json');v=data('saved');movie=parse(d)
    h,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    n=len(rows);ids=[r['native_id'] for r in rows]
    stamp=[r['source_us'] for r in rows]
    assert h['fps']==m['fps']==rate and h['committed']==n==h['reserved']
    assert not h['overflow'] and not h['coverage_partial'] and h['pid']>1
    assert all(r['commit']==1 and r['callback_index']==i and not r['prepare_rc'] for i,r in enumerate(rows))
    assert all(n==v[k] for k in ('seen','copied','submitted','harvested','written')) and v['state']=='idle'
    assert n==m['seen']==m['frames']==movie['frames'] and n>=2*rate
    assert m['dropped']==m['lost']==m['error']==0 and m['fourcc']=='aprn'
    path=Path((d/'clip').read_text().strip())
    assert v['last_clip']==str(path.parent/'.x2v-staging'/path.stem) and v['guard']==1
    assert path.parent==Path('/mnt/media_rw/ssd/X2V_RAW') and path.suffix=='.mov'
    assert all(y==x+1 and abs(b-a-1e6/rate)<600 for x,y,a,b in zip(ids,ids[1:],stamp,stamp[1:]))
    assert m['width']==3888 and m['height']==2912 and movie['fps']==rate
    log=(d/'quality').read_text()
    assert 'supplement base=5091 additions=42 effective=5133' in log
    assert re.search('X2V_DPC apply .*rc=0 mapped=5133',log)
    vals=re.search(r'seen=(\d+) active=(\d+) bypass=(\d+) missing=(\d+) video_iso=(\d+):(\d+) repaired=(\d+)',log)
    assert vals
    total,active,bypass,unknown,lo,hi,repairs=map(int,vals.groups())
    assert n==total==active+bypass and not unknown
    if lo>=800:assert active==n
    for title in ['focus','end']:
        u=(d/title).read_text()
        assert 'E_DriveModes_SlowBurst(6)' in u and 'Override(3)' in u
    s=(d/'restore').read_text()
    assert 'E_DriveModes_Single(0)' in s and re.search(r'E_CameraKeyOption_(None|Listen)',s)
    return dict(fps=rate,source_fps=round((n-1)*1e6/(stamp[-1]-stamp[0]),5),actual=n,span=ids[-1]-ids[0]+1,
        first=ids[0],last=ids[-1],file=path.name,continuous=True,source_gap_count=0,
        size=int((d/'size').read_text()),file_seconds=round(movie['duration'],4),write_peak_ms=m['write_ms_max'],
        slots_rejected=m.get('slot_wait_timeout'),dpc_sites=5133,iso_range=[lo,hi],noise_filtered=active,
        low_iso_bypass=bypass,actual_repairs=repairs,restored=True)
if __name__=='__main__':
    for rate in (24,25,30):
        d=Path(sys.argv[1])/str(rate)
        result=check(d,rate)
        print(result)
        (d/'check.json').write_text(json.dumps(result,indent=2)+'\n')
