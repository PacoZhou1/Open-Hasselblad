"""Host comparison on real, independent time slices. Do not train a scene-dependent profile."""
from pathlib import Path
import json,sys
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
from profiles import subframes, mad, curves, neighbours
from dark_holdout import DARK,PRIV,BASE
OUT=BASE/'full50-20261214'
def data():
    for src in [BASE/'quality-20261212/real8.mov',*sorted(PRIV.glob('*.mov')),*sorted(DARK.glob('*-on.first-samples.mov'))]:
        f=OUT/(src.stem+'.npy')
        if not f.exists():np.save(f,subframes(src).astype('uint16'))
        yield src.stem,np.load(f).astype('float32')
def bench(a):
    # Independent masks from the first two frames; never score across tile seams.
    mean=a[:2].mean(0)
    n=neighbours(mean)
    avg=n.mean(0)
    # Local signal guides the evaluation masks only. The firmware runs without
    # the references and without selecting a model on matching image data.
    sigma=np.sqrt(55**2+np.maximum(0,avg-256)*8)
    low=(avg<2048)
    ref=a[-4:]
    original=ref[...,2:-2,2:-2]
    motion=abs(original[-1]-original[0])>5*sigma
    flat=low&(np.ptp(n,0)<2.6*sigma)&(~motion)
    strength=abs(n[0]-n[1])/sigma
    groups=[(avg[...,2:-2]<8192)&(strength[...,2:-2]>=s)&(strength[...,2:-2]<t) for s,t in ((3,8),(8,1000))]
    def test(v):
        y=v.mean(0)
        diff=abs(y[...,4:]-y[...,:-4])
        return np.array([mad(np.diff(v,axis=0)[:,flat])]+[diff[g].mean() if g.sum()>100 else np.nan for g in groups])
    base=test(original)
    L,R,U,B=neighbours(ref)
    out={}
    for factor in (.55,1.0):
        # Compare inexpensive, spatially local CFA filters at two fixed gains.
        # No averaging across Bayer phases, clip boundary, or time.
        threshold=np.minimum(330,np.maximum(0,(original-256)*.066)+186)*factor
        maxerr=np.maximum(abs(L-original),abs(R-original))
        for name,N,S in [('row',(L+R)*.5,maxerr),('cross',(L+R+U+B)*.25,np.maximum(maxerr,np.maximum(abs(U-original),abs(B-original))))]:
            for den in [4,8]:
                accept=(S<threshold)&(original<8192)
                v=np.where(accept,original+np.rint((N-original)/den),original)
                out[f'{name}{den}_{factor}']=[round(x,2) if np.isfinite(x) else None for x in 100*(test(v)/base-1)]
    return {'raw':base[0],'n':int(flat.sum()),'samples':out}
if __name__=='__main__':
    m={k:bench(a) for k,a in data()}
    (OUT/'nr-compare.json').write_text(json.dumps(m,indent=2))
    for name,v in m.items():
        print(name,round(v['raw'],2),*[v['samples'][k] for k in ('row4_1.0','row8_1.0','cross4_1.0','row4_0.55')])
