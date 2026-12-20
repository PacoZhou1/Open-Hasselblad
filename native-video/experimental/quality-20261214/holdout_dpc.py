"""Body-local dark map vs stock modes. Replays decoded video, not pre-encode or preview.
Only aggregated counts may leave the private local verification directory."""
from pathlib import Path
from collections import Counter
import json, tempfile, sys
import numpy as np
from crossrate import D, dh, compact
import ctypes as ct

def mapped(a,coord,repair):
    if len(coord)<=32768:return dh.repair(a,coord,repair)
    # Only an offline upper bound. Evaluate every batch on the SAME immutable
    # frame, then apply all edits. The device has a hard 32768-site limit.
    plan=repair.plan
    sites=np.array(sorted(coord),dtype=np.uint32)
    out=a.copy()
    changes=set()
    for start in range(0,len(sites),32768):
        block=sites[start:start+32768]
        edits=np.zeros(len(block),np.uint32)
        if plan(a.ctypes.data,dh.W,a.size,block.ctypes.data,block.size,edits.ctypes.data):
            raise ValueError('plan refused')
        armed=(edits&0xff0000)!=0
        changes.update(block[armed].tolist())
        out.flat[block[armed]]=edits[armed]&65535
    return out,changes

def measure(path, groups, repair, n, dark):
    # Never process corrected neighbours in this experiment.
    before=Counter()
    after={k:Counter() for k in groups}
    changed={k:Counter() for k in groups}
    for a in dh.frames(path,n+2):
        found=set(dh.spikes(a))
        before.update(found)
        for name,coord in groups.items():
            b,changes=mapped(a,coord,repair)
            if name=='old_mid_deps':
                for index in tuple(changes):
                    y,x=divmod(index,dh.W)
                    if not (x&1) or y%6 not in (1,3):continue
                    r=y+(2 if y%6==3 else -2)
                    if 2<=r<dh.H-2:
                        b[r,x]=(int(b[r-2,x])+int(b[r+2,x])+1)//2
                        changes.add(r*dh.W+x)
            changed[name].update(changes)
            if dark:
                # Only recalculate differences at the corrected sample and
                # its same-phase neighbours; no support beyond that.
                review={i+y*dh.W+x for i in changes for x in (-2,0,2) for y in (-2,0,2)}
                residual=found-review
                if review:
                    k=np.array(sorted(review))
                    y,x=np.divmod(k,dh.W)
                    use=(y%2==x%2)&(x>=2)&(x<dh.W-2)&(y>=2)&(y<dh.H-2)
                    y,x,k=y[use],x[use],k[use]
                    hi=np.maximum.reduce([b[y+i,x+j] for i in (-2,0,2) for j in (-2,0,2) if j or i])
                    residual.update(k[b[y,x].astype(int)-hi>dh.GAP].tolist())
                after[name].update(residual)
    base={j for j,c in before.items() if c>=8}
    res=dict(stable=len(base),frames=n,variants={})
    for name,coord in groups.items():
        info=dict(size=len(coord),modified=sum(changed[name].values()),sites=len(changed[name]))
        if dark:
            post={j for j,c in after[name].items() if c>=8}
            info.update(covered=len(coord&base),remaining=len(post),new=len(post-base))
        res['variants'][name]=info
    return res

def run():
    short,medium,long=map(set,json.loads((dh.PRIV/'col-projected.json').read_text()))
    result={'domain':'decoded RGB mosaic, ISO 6400, 1/50, post-codec approximation','dark':{},'scene':{}}
    # Older acquisitions only. No target samples or factory coordinates in code.
    groups={'factory_short':short,'factory_all':short|medium|long}
    for level in ['strong','mid','lo']:
        groups['old_'+level]=set(json.loads((dh.PRIV/(level+'.json')).read_text()))-short
    groups['old_mid_deps']=groups['old_mid']
    with tempfile.TemporaryDirectory() as tmp:
        fn=dh.compile_repair(tmp)
        fn.plan=ct.CDLL(str(Path(tmp)/'repair.so')).x2v_dpc_plan
        fn.plan.argtypes=fn.argtypes[:-1]
        fn.plan.restype=ct.c_int
        for tag in ['fast2r24','fast2r25','fast1r30']:
            with compact(D/tag,12) as (f,n):
                assert n==12
                stats=measure(f,groups,fn,10,True)
                result['dark'][tag]=stats
                print(tag,stats,flush=True)
        for f in [dh.BASE/'quality-20261212/real8.mov',*sorted(dh.PRIV.glob('*.mov'))]:
            stats=measure(f,groups,fn,6,False)
            result['scene'][f.stem]=stats
            print(f.stem,stats,flush=True)
    path=D/'heldout-repair.json'
    path.write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':run()
