"""Local, body-specific supplementary map. Never package coordinates with code."""
from pathlib import Path
from collections import Counter
import numpy as np
import json, sys, tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
Q=HERE.parent/'quality-20261214'
B=ROOT/'local-verification/remaining-20261214'
sys.path.insert(0,str(Q))
from verify_holdout import build,review
from crossrate import dh,compact

def train_folder(folder):
    meta=json.loads((folder/'meta.json').read_text())
    ex=dh.tail(folder/'tail')
    if meta['fps'] not in (24,25,30) or ex['isosensitivity']!='6400' or int(ex['nativeVideoISO'])<5000:
        raise ValueError('wrong gain or readout')
    hist=Counter()
    with compact(folder,12) as (f,n):
        if n!=12: raise ValueError('need twelve full samples')
        for a in dh.frames(f,n):
            # Only intentionally recorded capped clips are eligible. Dark
            # corners of a natural scene are not a calibration exposure.
            y=a[::7,::7]
            half,p99,p999=np.percentile(y,[50,99,99.9])
            if not (200<=half<=360 and 340<p99<1400 and p999<2350):
                raise ValueError('unverified darkness')
            hist.update(dh.spikes(a,1400))
    hot={int(k) for k,count in hist.items() if count>=8}
    if not 0<len(hot)<256:raise ValueError('anomalous count')
    return hot

def learn():
    retired=[]
    for x in (24,25,30):retired.append(train_folder(B/f'cap{x}'))
    votes=Counter(k for found in retired for k in found)
    short=set(json.loads((dh.PRIV/'col-projected.json').read_text())[0])
    sites={k for k,v in votes.items() if v>=2}-short
    if not 0<len(sites)<=128:raise ValueError('unexpected number of repeat sites')
    if any(k//dh.W%2!=k%2 for k in sites):raise ValueError('red/blue phases only')
    return sites
def run():
    sites=learn()
    print('Validated repeated sites, excluding factory Short:',len(sites),flush=True)
    out={'extra':len(sites),'checks':{}}
    with tempfile.TemporaryDirectory() as tmp:
        fix=build(tmp)
        for fps in [30,25,24]:
            for suffix in ('','mid'):
                key=f'fir{fps}'+suffix
                with compact(B/key,12) as (f,n):
                    assert n==12
                    v=review(f,10,fps,sites,fix,True)
                out['checks'][key]=v
                print(key,v['2048'],v['4096'],flush=True)
        for key in ['nday','mrun','mwarm']:
            with compact(B/key,12) as (f,n):
                v=review(f,10,30,sites,fix,False)
                out['checks'][key]=v
                print(key,v['sites'],v['edits'],flush=True)
    (B/'extra-map-check.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
