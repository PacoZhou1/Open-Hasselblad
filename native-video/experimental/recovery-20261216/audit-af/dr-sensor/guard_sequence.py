"""Consecutive original sample proxies, separate from the three-frame summary.
Read existing subsets, no file rendering or invented capture identities.
"""
from guard_replay import DATA, OUT, HERE, frames, grid, json, subprocess, hashlib
import struct


def location(data,i):
    a=data.rindex(b'co64')
    s=data.rindex(b'stsz')
    n,=struct.unpack_from('>I',data,a+8)
    assert 0<=i<n and struct.unpack_from('>II',data,s+8)==(0,n)
    return [struct.unpack_from('>Q',data,a+12+8*i)[0],struct.unpack_from('>I',data,s+16+4*i)[0]]


def check(d):
    j=json.loads((d/'fullspeed.json').read_text())
    assert j['source']=='X2V_PRR_20261216_'+d.name and j['fps']==30
    ids=j['indices']
    assert ids==list(range(ids[0],ids[0]+90))
    source=(d/'tail').read_bytes()
    compact=(d/'fullspeed.mov').read_bytes()
    for k,i in enumerate(ids):
        assert location(source,i)==j['loc'][k]
        start,length=location(compact,k)
        assert length==j['loc'][k][1]
        assert hashlib.sha256(compact[start:start+length]).hexdigest()==j['sha256'][k]
    return ids


def blocks(d):
    ids=check(d)
    known=json.loads((OUT/'afternoon.json').read_text())['clips'][d.name]['samples']
    match={s['index']:s['bayer_digest'] for s in known if s['index'] in ids}
    assert match
    rows=[]
    for i,raw,p in frames(d/'fullspeed.mov',ids):
        if i in match: assert hashlib.sha256(raw).hexdigest()[:16]==match[i]
        rows.append(grid(raw,256,65535,65408))
    assert len(rows)==90
    return dict(sourceStart=ids[0],agreesWithSubset=list(match),rows=rows)

REPLAY="""
const input=JSON.parse(require("fs").readFileSync(0,"utf8"));
const result={};
for (const key of Object.keys(input)) {
    const row=input[key], sequence=row.rows.map(v=>guardMeasure(...v));
    const runs=[];
    // Producer due at >=200ms; simulate 6- or 7-frame sampling at 30p.
    // UI receives at 250ms. Enumerate both clocks' relative phase on a half-frame grid.
    for (const step of [6,7]) for (let offset=0;offset<step;offset++) {
        for (let polling=0;polling<15;++polling) {
            let prior=null,last=-1,advice=[],times=[];
            for(let tick=polling;tick<180;tick+=15) {
                const index=offset+Math.floor((tick/2-offset)/step)*step;
                if(index<0 || index===last)continue;
                last=index;
                const m={...sequence[index]};
                m.advice12=guardVote(m,prior);
                prior=m;
                advice.push(-prior.advice12/4);
                times.push(Math.round(tick*1000/60));
            }
            let changes=0,reversals=0;
            for (let i=1;i<advice.length;i++){
                changes+=advice[i]!==advice[i-1];
                if (i>=2 && advice[i]===advice[i-2] && advice[i]!==advice[i-1]) reversals++;
            }
            const first=advice.findIndex(v=>v>0);
            runs.push({advice:advice.join(""),changes,reversals,first:first<0?null:times[first],
                       final:advice.at(-1),peak:Math.max(...advice)});
        }
    }
    function range(k){
        const all=runs.map(r=>r[k]).filter(x=>x!==null).sort((a,b)=>a-b);
        return all.length ? [all[0],all[Math.floor(all.length/2)],all.at(-1)] : [];
    }
    function counts(arr) {
        return arr.reduce((out,n)=>{out[n]=(out[n]||0)+1;return out},{});
    }
    result[key]={sourceStart:row.sourceStart,sourceEnd:row.sourceStart+89,
        agreesWithSubset:row.agreesWithSubset,frames:sequence.length,
        singleThirds:counts(sequence.map(m=>m.trialThirds)),
        singleSequence:sequence.map(m=>m.trialThirds).join(""),
        variants:runs.length,reversals:range("reversals"),changes:range("changes"),
        firstMs:range("first"),finalThirds:counts(runs.map(m=>m.final)),
        peakThirds:counts(runs.map(m=>m.peak)),example:runs[0].advice,
        variantsWithReversals:runs.filter(r=>r.reversals>0).length};
}
console.log(JSON.stringify(result));
"""


def run():
    payload={k:blocks(DATA/k) for k in ('144643','145619','172827','174240')}
    script=(HERE/'HighlightGuard.js').read_text()+'\n'+REPLAY
    answer=subprocess.run(['node','-e',script],input=json.dumps(payload),
                          check=True,text=True,stdout=subprocess.PIPE)
    return dict(scope='4 x 90 contiguous PRR packet SHA matches. 32-grid decoded near-top proxy only. '
                      'Simulated 30p delivery phases at 200/233ms source and 250ms UI. '
                      'Trial values are positive magnitudes in thirds; ranges [min,median,max]. '
                      'Reversal means a one-sample switchback. No native fused ID or live timing inferred.',
                clips=json.loads(answer.stdout))


if __name__=='__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
