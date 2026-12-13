"""Host-only tests. Read archived camera samples, emit counts, never export sensor maps."""
import json,subprocess
from pathlib import Path
import numpy as np
from nr_bench import DEC,DARK,OUT,denoise,model,neighbours,subframes
PRIVATE=OUT.parent/'shutter-20261213'/'private'

def persistent(movie):
    # The same eight R or B neighbours used by the product, without mixing CFA phases.
    with subprocess.Popen([DEC,'-v','error','-i',movie,'-frames:v','8','-pix_fmt',
                           'bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE) as p:
        votes=np.zeros((2908,3884),np.uint8)
        n=0
        while buf:=p.stdout.read(3888*2912*2):
            n+=1
            if n<=2:continue
            x=np.frombuffer(buf,'<u2').reshape(2912,3888)
            mx=np.maximum.reduce([x[i:2908+i,j:3884+j] for i in (0,2,4) for j in (0,2,4) if (i,j)!=(2,2)])
            votes+=x[2:-2,2:-2].astype(np.int32)-mx>2048
        assert p.wait()==0 and n>=6
    y,x=np.where(votes>=n-3)
    same=y%2==x%2
    return set(((y[same]+2)*3888+x[same]+2).tolist())

def compare(movie):
    # Fit two frames, use the next two for structure, test the final four on the same mask.
    a=subframes(movie)
    if len(a)<8:raise ValueError("Need two independent reference pairs and four test frames")
    r,s=model(a)
    m=a[2:4].mean(axis=0)
    nb=neighbours(m)
    avg=nb.mean(axis=0)
    sg=np.sqrt(r+s*np.maximum(avg-256,0))
    flat=(np.ptp(nb,axis=0)<2.5*sg)&(avg<2048)
    edge=(abs(nb[1]-nb[0])>8*sg)&(avg<4096)
    t=a[-4:]
    raw=t[...,2:-2,2:-2]
    test=denoise(t,r,s)
    # Flag moving / lighting-unstable patches using spatial mean over all CFA phases.
    # Each 124x124 patch -> 31x31 blocks of 4x4; do not threshold individual test residuals.
    def tiles(x):
        return x.reshape(*x.shape[:-2],31,4,31,4).mean(axis=(-3,-1))
    stable=np.ptp(tiles(raw),axis=0)<1.5*tiles(sg)
    mask=flat&stable.repeat(4,-2).repeat(4,-1)
    def mad(diff):
        return float(np.median(abs(diff-np.median(diff)))*1.04836)
    def stats(x):
        d=np.diff(x,axis=0)[:,mask]
        delta=x[...,4:]-x[...,:-4]
        return dict(robust=mad(d),std=float(d.std()/np.sqrt(2)),mean=float(x[:,mask].mean()),
                    edge=float(abs(delta[:,edge[...,2:-2]]).mean()) if edge.sum()>100 else None)
    if mask.sum()<1000: return dict(flat=int(flat.sum()),stable=int(mask.sum()),valid=False)
    b,c=stats(raw),stats(test)
    return dict(flat=int(flat.sum()),stable=int(mask.sum()),valid=True,before=b,after=c,
                noise_change_pct=round(100*(c['robust']/b['robust']-1),1) if b['robust'] else None)

if __name__=="__main__":
    tiers=[set(a) for a in json.loads((PRIVATE/'col-projected.json').read_text())]
    sets={mode:[persistent(f) for f in sorted(DARK.glob('*-'+mode+'.first-samples.mov'))] for mode in ('on','off')}
    assert all(len(g)==3 for g in sets.values())
    off,on=(set.intersection(*sets[k]) for k in ('off','on'))
    # Learn from the 24 and 25 dark clips, but require the two states independently.
    train=set.intersection(*[s for g in sets.values() for s in g[:2]])
    held=set.intersection(*[g[2] for g in sets.values()])
    print(dict(off=len(off),on=len(on),both=len(off&on),on_by_tier=[len(on&s) for s in tiers],
               train=len(train),held=len(held),confirmed=len(held&train)))
    for f in [OUT/'real8.mov',*sorted(PRIVATE.glob('*.mov'))]:
        print(f.name,compare(f))
