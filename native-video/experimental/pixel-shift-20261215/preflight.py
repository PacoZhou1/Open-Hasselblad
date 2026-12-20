"""Offline preflight, never issues body commands or changes original RAWs.
Usage: .../preflight.py f0.3FR f1.3FR f2.3FR f3.3FR f4.3FR f5.3FR
Image translation in original sensor pixels. No actuator positions as priors.
"""
from pathlib import Path
import json,sys
import cv2
import numpy as np
import tifffile
from audit import inspect
GRID=(.16,.50,.84)
EDGE=512
LIMIT=.20  # engineering screen, not a factory tolerance
def nominal(dx):
    return np.array([(0,0),(0,-1),(dx,0),(dx,-1),(.5*dx,-.5),(.5*dx,-1.5)])
def open_raw(p):
    spec=inspect(p)
    with tifffile.TiffFile(p) as f:
        pages=list(f.pages)
        pages.extend(sub for pg in list(pages) if pg.pages for sub in pg.pages)
        raw,=[pg for pg in pages if int(pg.photometric)==32803]
        start=raw.dataoffsets[0]
    x,y=spec['crop'];w,h=spec['active']
    raw=np.memmap(p,dtype='<u2',mode='r',shape=spec['shape'],offset=start)
    out=raw[y:y+h,x:x+w]
    assert out.shape==(h,w)
    return out
def patches(raw):
    h,w=raw.shape
    for fy in GRID:
        for fx in GRID:
            x=round((w*fx-EDGE)/2)*2;y=round((h*fy-EDGE)/2)*2
            yield raw[y:y+2*EDGE,x:x+2*EDGE]
def planes(tile):
    return np.asarray([tile[y::2,x::2] for y in range(2) for x in range(2)],dtype=np.float32)
def extract(a):
    # Same CFA phase only, keep broad channel differences out of the fit.
    # The second Gaussian rejects slowly varying illumination.
    p=cv2.GaussianBlur(a,(0,0),1.9)
    high=p-cv2.GaussianBlur(p,(0,0),8)
    sd=float(high[20:-20,20:-20].std())
    if sd<6 or not np.isfinite(sd):return None
    p=high/sd
    def crop(x):return x[20:-20:2,20:-20:2].copy()
    # No orthogonal smoothing of gradients: a Sobel derivative on top
    # of the optical low-pass systematically overestimated translations.
    d=np.array([[1,-8,0,8,-1]],dtype=np.float32)/12
    gx=cv2.filter2D(p,-1,d)
    gy=cv2.filter2D(p,-1,d.T)
    return crop(p),crop(gx),crop(gy)
def estimate(a,b):
    if a is None or b is None:return None
    # Symmetric first derivative is centered between the two exposures.
    x=.5*(a[1]+b[1]);y=.5*(a[2]+b[2]);d=a[0]-b[0]
    dot=lambda x,y:float((x*y).mean(dtype=np.float64))
    def fit(target):
        xx,xy,yy=dot(x,x),dot(x,y),dot(y,y)
        det=xx*yy-xy*xy
        if det<.018*(xx+yy)**2 or det<1e-6:return None
        xd,yd=dot(x,target),dot(y,target)
        return (xd*yy-yd*xy)/det,(yd*xx-xd*xy)/det
    first=fit(d)
    if first is None or max(map(abs,first))>1.6:return None
    ux,uy=first
    # Trapezoid integration of the two endpoint gradients has a cubic
    # error term. Apply the directional second difference to their
    # projection. The sampled gradient lattice spacing here is two.
    kernel=np.array([[ux*uy/2,uy*uy,-ux*uy/2],
                     [ux*ux,-2*(ux*ux+uy*uy),ux*ux],
                     [-ux*uy/2,uy*uy,ux*uy/2]],np.float32)/48
    target=d+cv2.filter2D(x*ux+y*uy,-1,kernel)
    dx,dy=fit(target)
    err=target-x*dx-y*dy
    if dot(err,err)>.045 or max(abs(dx),abs(dy))>1.4:return None
    return np.array([dx,dy])*2

def check(tiles):
    # tiles[place][frame][CFA parity, row, column]. All positions are
    # measured first; expected Auto6 order is compared only at the end.
    stats=[];invalid=[];unstable=[]
    for i,group in enumerate(tiles):
        if len(group)!=6:raise ValueError('need six samples per tile')
        ref=[extract(a) for a in group[0]]
        trial=[np.zeros(2)]
        for frame in group[1:]:
            shifts=[estimate(a,extract(b)) for a,b in zip(ref,frame)]
            good=[x for x in shifts if x is not None]
            if len(good)<2:break
            center=np.median(good,axis=0)
            if np.max(np.linalg.norm(good-center,axis=1))>.12:break
            trial.append(center)
        if len(trial)==6:stats.append(trial)
        else:
            invalid.append(i)
            if sum(estimate(a,a) is not None for a in ref)>=2:unstable.append(i)
    result=dict(usable=len(stats),rejected_tiles=invalid,total=len(stats)+len(invalid),
                threshold_px=LIMIT,eligible=False,unstable=unstable)
    if not stats:
        return dict(result,reason='no stable tile')
    med=np.median(stats,axis=0)
    sign=min((-1,1),key=lambda s:np.linalg.norm(med-nominal(s)))
    dist=np.linalg.norm(med-nominal(sign),axis=1)
    spread=np.linalg.norm(stats-med,axis=2)
    locs=[(i%3,i//3) for i in range(len(stats)+len(invalid)) if i not in invalid]
    reason='nominal geometry only'
    if len(locs)<5 or len({x for x,y in locs})<3 or len({y for x,y in locs})<3:reason='insufficient coverage'
    elif unstable:reason='stable texture disappeared'
    elif np.max(spread)>.15:reason='local motion / disagreement'
    elif np.max(dist)>LIMIT:reason='wrong order or off-grid'
    result.update(dx=sign,xy=med.round(4).tolist(),max_mismatch=float(dist.max()),
                  max_disagreement=float(spread.max()),reason=reason,
                  eligible=reason=='nominal geometry only')
    return result

def actual(files):
    if len(files)!=6 or len({(p.stat().st_dev,p.stat().st_ino) for p in files})!=6:
        raise ValueError('six distinct 3FR inputs required')
    readers=[patches(open_raw(f)) for f in files]
    return check(([planes(p) for p in batch] for batch in zip(*readers)))
if __name__=='__main__':
    verdict=actual([Path(f) for f in sys.argv[1:]])
    print(json.dumps(verdict,indent=2))
    sys.exit(0 if verdict['eligible'] else 1)
