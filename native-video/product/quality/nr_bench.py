"""Offline Bayer noise study. Never writes a movie or persistent calibration.
Use the first two frames only to estimate a shot/read-noise model. Reserve the
last four to check repeatability and real edge attenuation separately."""
from pathlib import Path
import subprocess, json
import numpy as np
from build_quality import OUT,ROOT

LOCAL=ROOT/'local-verification'
DEC=LOCAL/'false-colour-20261110/decoder/ffmpeg'
DARK=LOCAL/'video-standby-usb-noise-20261209/device-dpc/decoded'

def subframes(movie):
    with subprocess.Popen([DEC,'-v','error','-i',movie,'-pix_fmt','bayer_rggb16le',
                           '-f','rawvideo','-y','/dev/fd/1'],stdout=subprocess.PIPE) as p:
        tile=[]
        while True:
            b=p.stdout.read(3888*2912*2)
            if not b:break
            a=np.frombuffer(b,'<u2').reshape(2912,3888)
            # Disjoint contiguous crops: no neighbours from a different tile.
            tile.append(np.stack([a[y:y+128,x:x+128] for y in range(128,2800,544)
                                  for x in range(128,3700,640)]))
        assert p.wait()==0 and len(tile)>=6
        return np.array(tile,dtype=np.float32)

def neighbours(a):
    return np.stack([a[...,2:-2,:-4],a[...,2:-2,4:],a[...,:-4,2:-2],a[...,4:,2:-2]],axis=0)

def model(a):
    m=(a[0]+a[1])*.5
    avg=neighbours(m).mean(axis=0)
    delta=(a[0]-a[1])[...,2:-2,2:-2]
    sig=[]
    for lo,hi in zip((128,384,640,1024,2048,4096),(384,640,1024,2048,4096,8192)):
        take=(avg>=lo)&(avg<hi)
        if take.sum()<1000:continue
        s=float(np.median(abs(delta[take]-np.median(delta[take])))*1.04836)
        sig.append((max(float(np.median(avg[take]))-256,0),s*s))
    if not sig:raise RuntimeError('no measured bins')
    b,c=np.polyfit(*np.array(sig).T,1) if len(sig)>2 else (0,sig[0][1])
    return float(np.clip(c,30**2,150**2)),float(np.clip(b,0,64))

def denoise(a,read,shot):
    # Symmetric pair exchange conserves each CFA phase's mean. Detect structure
    # in a wider window before shrinking the difference between two neighbours.
    pair=np.zeros_like(a)
    sig=np.sqrt(read+shot*np.maximum(a-256,0))
    conf=np.zeros_like(a)
    gradient=np.ptp(neighbours(a),axis=0)
    response=np.clip((5.5-gradient/sig[...,2:-2,2:-2])*.5,0,1)
    # A detected edge shields each endpoint, including its near side.
    conf[...,2:-2,2:-2]=response
    inner=conf[...,2:-2,2:-2]
    inner[...,2:-2,2:-2]=np.minimum(response[...,2:-2,2:-2],neighbours(response).min(axis=0))
    conf*=np.clip((8192-a)/4096,0,1)
    for dx,dy in ((0,2),(2,0)):
        i=(...,slice(None,-dy or None),slice(None,-dx or None))
        j=(...,slice(dy,None),slice(dx,None))
        diff=a[j]-a[i]
        mask=np.minimum(conf[i],conf[j])
        mask*=np.clip(3.75-abs(diff)/np.minimum(sig[i],sig[j]),0,1)
        exchange=np.rint(diff*mask*.115)
        pair[i]+=exchange
        pair[j]-=exchange
    b=a+pair
    for y,x in ((0,0),(1,0),(0,1),(1,1)):
        assert np.sum(pair[...,y::2,x::2],dtype=np.float64)==0
    return b[...,2:-2,2:-2]

def evaluate(f):
    a=subframes(f)
    read,shot=model(a)
    t=a[-4:]
    raw=t[...,2:-2,2:-2]
    den=denoise(t,read,shot)
    ref=a[:2].mean(axis=0)
    nbr=neighbours(ref)
    avg=nbr.mean(axis=0)
    sigma=np.sqrt(read+shot*np.maximum(avg-256,0))
    flat=(np.ptp(nbr,axis=0)<2.5*sigma)&(avg<2048)
    edge=(abs(nbr[1]-nbr[0])>8*sigma)&(avg<4096)
    def measure(b):
        noise=np.diff(b,axis=0)[:,flat]
        step=b[...,4:]-b[...,:-4]
        return dict(temporal_std=float(noise.std()/np.sqrt(2)),mean=float(b[:,flat].mean()),
                    edge_contrast=float(np.mean(abs(step[:,edge[...,2:-2]]))) if edge.sum()>100 else None)
    old,new=measure(raw),measure(den)
    return dict(flat_sites=int(flat.sum()),edge_sites=int(edge.sum()),read=read,shot=shot,
                before=old,after=new,temporal_reduction_pct=round(100*(1-new['temporal_std']/old['temporal_std']),1))

if __name__=='__main__':
    log={}
    for f in [OUT/'real8.mov',*sorted(DARK.glob('*-on.first-samples.mov'))]:
        log[f.name]=evaluate(f)
        print(f.name,log[f.name])
    (OUT/'nr-study.json').write_text(json.dumps(log,indent=2))
