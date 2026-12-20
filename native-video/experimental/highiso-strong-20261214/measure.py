"""Match exposures and frame rates before comparing real ProRes RAW samples.

This is a host-only analysis. It never deploys code or opens a device.
"""
from pathlib import Path
import sys,json
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'throughput-20261214'))
from dark import B,dark,compact,dh

def read(f):return json.loads(f.read_text())

def same_conditions(a,b):
    for key in ('fps','exposure','prr_gain'):
        if a[key]!=b[key]:raise ValueError((key,a[key],b[key]))

def fir(redecode=False):
    # Only 30p has a matching unmodified h capture. Never attribute
    # 24p/25p results to h when only the lighter filter was measured.
    pairs={'fir30':'ref30','fir30mid':'ref30mid','fir25':'cap25','fir25mid':'mid25',
           'fir24':'cap24','fir24mid':'cap24mid'}
    prior=read(B/'noise.json')['cases']
    frames=read(B/'evidence.json')['cases']
    dest=B/'all-fir-noise.json'
    cached={} if redecode else read(dest)
    results={}
    for name,base in pairs.items():
        a=prior[base]
        b=cached[name] if name in cached else dark(B/name)[0]
        same_conditions(a,b)
        assert a['filter'] == (not base.startswith('ref'))
        assert b['filter'] and frames[name]['continuous'] and frames[name]['fps']==a['fps']
        out={k:b[k] for k in a}
        out.update(reference=base,reference_filter='light' if a['filter'] else '14h',
                   frames=frames[name]['recorded'])
        for metric in ['temporal_paired_sigma','robust_mad']:
            ratio=np.array(b[metric])/np.array(a[metric])
            out[metric+'_delta_pct']=np.round((ratio-1)*100,2).tolist()
            out[metric+'_ratio_med']=round(float(np.median(ratio)),4)
        results[name]=out
        print(name,base,out['frames'],out['temporal_paired_sigma_delta_pct'])
    dest.write_text(json.dumps(results,indent=2)+'\n')

def temporal():
    # Fixed native ROIs and nine temporal differences, no registration,
    # no display transfer and no interpolation. Motion adds residual here.
    boxes={'dark chair':(243,402,69,24),'floor':(474,551,84,41),
           'ceiling':(80,74,80,43),'weave':(439,384,42,34)}
    results={}
    for tag in ['roomref','roomfir','roomnew']:
        folder=B/tag
        meta=read(folder/'meta.json')
        assert meta['gain_first']==meta['gain_last'] and not meta['gain_missing_frames']
        r=dict(fps=meta['fps'],exposure=dh.tail(folder/'tail'),prr_gain=meta['gain_first'],areas={})
        # roomref used a slightly different shutter and gain; report
        # separately. roomfir is the strict bypass control for roomnew.
        if tag=='roomnew':same_conditions(results['roomfir'],r)
        if tag in ('roomfir','roomnew'):
            stats=(folder/'stats').read_text()
            key='bypass' if tag=='roomfir' else 'active'
            assert f"{key}={meta['frames']} " in stats
        with compact(folder,12) as (path,n):
            assert n==12
            crops={k:[] for k in boxes}
            for frame in dh.frames(path,n):
                for k,(x,y,w,h) in boxes.items():
                    crops[k].append(frame[4*y:4*(y+h),4*x:4*(x+w)].copy())
        for k,data in crops.items():
            a=np.asarray(data,'f4')
            assert len(a)==10
            d=np.diff(a,axis=0)
            d-=np.median(d,axis=(1,2),keepdims=True)
            val=np.sqrt(np.minimum(d*d,np.percentile(abs(d),99.9)**2).mean()/2)
            r['areas'][k]=dict(median=float(np.median(a)),sigma=round(float(val),2))
        results[tag]=r
        print(tag,r['areas'])
    (B/'comparison'/'temporal.json').write_text(json.dumps(dict(areas_xywh_4px=boxes,frames='3..12',
        units='decoded U16, observed temporal residual, p99.9 winsorized',cases=results),indent=2)+'\n')

if __name__=='__main__':
    fir('--decode' in sys.argv)
    temporal()
