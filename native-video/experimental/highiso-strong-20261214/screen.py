"""Evaluate the actual on-disk RAW and independent texture samples, no camera I/O."""
import json,sys
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/remaining-20261214'
F=ROOT/'local-verification/full50-20261214'
sys.path.insert(0,str(HERE.parent/'quality-20261214'))
from replay import scores
from crossrate import compact,dh

def tiles(tag):
    # Sample whole same-phase neighbourhoods, not the first dark corner.
    with compact(OUT/tag,12) as (movie,n):
        assert n==12
        samples=[np.stack([a[y:y+128,x:x+128] for y in range(220,2690,544)
                  for x in range(208,3700,600)]) for a in dh.frames(movie,n)]
    return np.stack(samples)

def trial(raw,q0,q1,gain,weight):
    # Simulate the filter on decoded frames. Final acceptance uses a fresh
    # camera recording; the decoder and the pre-pass see different domains.
    x=raw.astype('i4')
    c=x[...,2:-2,2:-2]
    l,r=x[...,2:-2,:-4],x[...,2:-2,4:]
    t,b=x[...,:-4,2:-2],x[...,4:,2:-2]
    z=np.maximum(np.maximum(abs(c-l),abs(c-r)),np.maximum(abs(c-t),abs(c-b)))
    signal=np.maximum(0,c-256)
    gate=np.minimum(np.minimum(q1*2,928),q0*gain+(signal>>3))
    eligible=(signal<7328)&(z<gate)
    if weight==2: smooth=(l+r+t+b+4*c+4)//8
    else:smooth=(3*(l+r+t+b)+4*c+8)//16
    out=raw.copy()
    out[...,2:-2,2:-2]=np.where(eligible,smooth,c)
    return out

def run():
    scoreset={}
    for iso,tag,a,b in [(12672,'ref30',137,562),(5000,'ref30mid',93,356)]:
        dark=tiles(tag)
        results={}
        def temporal(z):
            d=np.diff(z[...,4:-4,4:-4].astype('f4'),axis=0)
            d-=np.median(d,axis=(1,2,3),keepdims=True)
            return np.sqrt(np.mean(np.minimum(d**2,np.percentile(abs(d),99.9)**2))/2)
        baseline=temporal(dark)
        for mul,weight in [(3,1),(4,1),(5,1),(6,1),(5,2)]:
            high=trial(dark,a,b,mul,weight)
            res=dict(dark_delta=round(float((temporal(high)/baseline-1)*100),2))
            for f in ('real8','X2V_PRR_20261213_074424','X2V_PRR_20261213_074736'):
                raw=np.load(F/(f+'.npy'))
                modified=trial(raw,a,b,mul,weight)
                y=scores(raw,modified)
                res[f]=[y[k] for k in ('rms_pct','edge_medium_pct','edge_strong_pct')]
            results[f'{mul}x-{weight}']=res
            print(iso,mul,weight,res['dark_delta'],res['real8'],res['X2V_PRR_20261213_074736'],flush=True)
        scoreset[iso]=results
    (OUT/'screening.json').write_text(json.dumps(scoreset,indent=2,allow_nan=False)+'\n')
if __name__=='__main__':run()
