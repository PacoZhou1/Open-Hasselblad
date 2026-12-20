"""Measure the camera's actual compressed Bayer output, not preview pixels.

Work locally on verified, complete MOV samples. Never export a body-specific map.
"""
import json, re, sys
from pathlib import Path
from collections import Counter
from statistics import median
import numpy as np

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
B=ROOT/'local-verification/remaining-20261214'
sys.path.insert(0,str(HERE.parent/'quality-20261214'))
from crossrate import dh, compact

def dark(folder):
    mov=dh.tail(folder/'tail')
    # The H/M knob, native gain and exposure duration are independent.
    stats=(folder/'stats').read_text()
    used=re.search(r'seen=(\d+) active=(\d+) bypass=(\d+) missing=(\d+) video_iso=(\d+):(\d+)',stats)
    if used:
        n,enabled,bypassed,missing,low,high=map(int,used.groups())
        assert enabled==n and not (bypassed or missing) and low==high==int(mov['nativeVideoISO'])
    m=json.loads((folder/'meta.json').read_text())
    assert m['gain_first']==m['gain_last'] and not m['gain_missing_frames']
    maps=[set(a) for a in json.loads((dh.PRIV/'col-projected.json').read_text())]
    hist=Counter()
    levels=[]
    sigmas=[]
    mad=[]
    previous=None
    with compact(folder,12) as (f,n):
        assert n==12
        for a in dh.frames(f,n):
            hist.update(dh.spikes(a))
            # Sample all phases across the central area, always at the same sites.
            x=np.stack([a[240+dy:2672:6,240+dx:3648:6] for dy in (0,1) for dx in (0,1)]).astype('f4')
            levels.append(np.percentile(x,[1,50,99,99.9]).tolist())
            if previous is not None:
                delta=(x-previous).reshape(4,-1)
                delta-=np.median(delta,axis=1,keepdims=True)
                mad.append(np.median(abs(delta),axis=1)*1.048358)
                trim=np.percentile(abs(delta),99.9,axis=1,keepdims=True)
                sigmas.append(np.sqrt(np.minimum(delta**2,trim**2).mean(1)/2))
            previous=x
    stable={int(k) for k,v in hist.items() if v>=8}
    bright=np.median(levels,axis=0)
    if not bright[1]<4096 or not bright[2]<12288:raise ValueError('not a dark frame')
    return dict(exposure=mov,prr_gain=m['gain_first'],fps=m['fps'],filter=bool(used),
        levels=np.rint(bright).astype(int).tolist(),temporal_paired_sigma=np.round(np.median(sigmas,axis=0),2).tolist(),
        robust_mad=np.round(np.median(mad,axis=0),2).tolist(),
        persistent=len(stable),in_short=len(maps[0]&stable),in_any_oem=len(set.union(*maps)&stable),
        prr_MB=m['bytes']/m['frames']/1e6),stable

def run():
    rows={}; sets={}
    tests=['cap30','ref30','cap30mid','ref30mid','cap24','cap24mid','cap25','mid25']
    for name in tests:
        row,hot=dark(B/name)
        rows[name]=row;sets[name]=hot
        print(name,row['levels'],row['temporal_paired_sigma'],len(hot),row['in_short'],row['in_any_oem'],flush=True)
    summary=dict(cases=rows,rule="12 decoded, discard first 2. 8/10 red or blue same-phase neighbor gaps >2048. Temporal SD after p99.9 winsorization per phase, 9 consecutive differences. All levels decoded U16.",comparisons={})
    for k in ('30','30mid'):
        a,b=[rows[s+k] for s in ('ref','cap')]
        assert a['exposure']==b['exposure'] and a['prr_gain']==b['prr_gain']
        key=a['exposure']['isosensitivity']
        compare={}
        for metric in ['temporal_paired_sigma','robust_mad']:
            before,after=[np.asarray(r[metric]) for r in (a,b)]
            compare[metric+'_delta_pct']=np.round((after/before-1)*100,2).tolist()
        compare['shared_persistent']=len(sets['ref'+k]&sets['cap'+k])
        summary['comparisons'][key]=compare
    summary['shared_six']=len(set.intersection(*(v for k,v in sets.items() if not k.startswith('ref'))))
    print(summary['comparisons'],summary['shared_six'])
    (B/'noise.json').write_text(json.dumps(summary,indent=2)+'\n')
if __name__=='__main__':run()
