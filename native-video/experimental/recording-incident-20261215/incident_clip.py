"""Offline audit only. Never satisfies the strict installation gate for partial captures."""
from pathlib import Path
import json, re, sys
sys.path.insert(0,str(Path(__file__).resolve().parent.parent/'full50-20261214'))
from atoms import parse

def audit(d):
    meta=json.loads((d/'meta.json').read_text())
    saved=json.loads((d/'saved').read_text())
    mov=parse(d)
    header,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    mode=meta['fps']
    n=meta['frames']
    assert mode==mov['fps']==header['fps'] and mode in (24,25,30)
    assert n==meta['seen']==header['reserved']==mov['frames'] and meta['fourcc']=='aprn'
    assert all(saved[k]==n for k in ('seen','submitted','harvested','written','last_frames'))
    assert all(meta[k]==saved[k]==0 for k in ('dropped','lost','error'))
    assert header['committed']==len(rows)==min(n,header['capacity'])
    assert n-len(rows)==header['overflow'] and bool(header['overflow'])==header['coverage_partial']
    clock=re.findall(r'X2V_QUALITY clock samples=(\d+) first=(\d+) last=(\d+) breaks=(\d+) reversals=(\d+) span=(\d+) longest=(\d+)',(d/'quality').read_text())
    # A second take appends to the same service log. Bind the last clock to the first callback too.
    assert clock and int(clock[-1][1])==rows[0]['native_id']
    count,first,last,breaks,reversals,span,longest=map(int,clock[-1])
    assert count==n==last-first+1 and breaks==reversals==0
    assert span==meta['source_span_raw']==saved['source_span_raw']
    assert abs(longest-1e6/mode)<600 and abs((n-1)*1e6/span-mode)<.01
    assert all(r['native_id']==first+i and i==r['callback_index'] and r['commit']==1 and r['prepare_rc']==0 for i,r in enumerate(rows))
    assert all(abs(b['source_us']-a['source_us']-1e6/mode)<600 for a,b in zip(rows,rows[1:]))
    assert all('Override(3)' in (d/k).read_text() and 'SlowBurst(6)' in (d/k).read_text() for k in ('focus','end'))
    return dict(name=Path((d/'clip').read_text().strip()).name,frames=n,fps=mode,
                duration=round(mov['duration'],3),source_span=[first,last],source_breaks=breaks,
                detailed_frames=len(rows),detail_missing=header['overflow'],dropped=meta['dropped'],
                first_callback_ms=round((rows[0]['arrival_mono_ns']-header['recording_enable_before_ns'])/1e6,2))
if __name__=='__main__':
    for arg in sys.argv[1:]:
        d=Path(arg)
        data=audit(d)
        print(data)
        (d/'aggregate.json').write_text(json.dumps(data,indent=2)+'\n')
