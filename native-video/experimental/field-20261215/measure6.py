"""Cross-check actual photographic translations over multiple spatial scales.
One displacement is fitted per full field, plus independent blocks;
no scheduled or mechanical translation is included in the estimate."""
import sys,json
from pathlib import Path
import cv2,numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'next-20261215'))
import merge as m
def raw(file):
    with file.open('rb')as f:
        off,info=m.frame(f)
    a=np.memmap(file,mode='r',dtype='<u2',offset=off,shape=(info['height'],info['stride']))[:,:info['width']]
    b=cv2.resize(a[:8736],(2914,2184),interpolation=cv2.INTER_AREA).astype('f4')
    return b,info
def crosscheck(path):
    sys.path.insert(0,str(HERE.parents[2]/'resources/toolchains/dng-validation-python'))
    import rawpy
    with path.open('rb')as fp:offset,info=m.frame(fp)
    buf=np.memmap(path,mode='r',dtype='<u2',offset=offset,shape=(info['height'],info['stride']))[:,:info['width']]
    with rawpy.imread(str(path))as oracle:
        cfa=''.join(chr(oracle.color_desc[i]) for i in oracle.raw_colors[96:98,128:130].ravel())
        assert cfa=='RGGB' and oracle.white_level==info['white']
        assert np.array_equal(buf,oracle.raw_image[96:8838,128:11784])
        return dict(cfa=cfa,white=info['white'],tag_black=info['black'],pixels=int(buf.size),
                    reported_black=oracle.black_level_per_channel)
def filtered(z,sigma):
    t=cv2.GaussianBlur(z,(0,0),sigma)
    a=t-cv2.GaussianBlur(t,(0,0),sigma*5)
    diff=np.float32([[1,-8,0,8,-1]])/12
    return np.stack([a,cv2.filter2D(a,-1,diff),cv2.filter2D(a,-1,diff.T)],axis=2)[40:-40:2,40:-40:2]
def estimate(a,b):
    delta=a[...,0]-b[...,0]
    u,v=np.moveaxis(.5*(a[...,1:]+b[...,1:]),-1,0)
    def rows(t):return np.array([np.mean(t*x,dtype='f8') for x in (u,v)])
    cov=np.stack([rows(u),rows(v)])
    if np.linalg.cond(cov)>80:return None
    xy=np.linalg.solve(cov,rows(delta))
    residual=delta-u*xy[0]-v*xy[1]
    return [round(float(v),4)for v in [*list(xy*4),np.std(residual)/np.sqrt(cov.trace()),np.std(a[...,0])]]
def tiles(x):
    return [c for r in np.array_split(x,3,axis=0)for c in np.array_split(r,3,axis=1)]

def evaluate(files):
    focus=[]
    first,base=raw(files[0])
    scales=(1.6,3.5,6)
    refs=[filtered(first,k)for k in scales]
    for p in files[1:]:
        b,t=raw(p)
        out={'white':t['white'],'exposure':t['capture'],'fits':{}}
        for sigma,a in zip(scales,refs):
            other=filtered(b,sigma)
            out['fits'][sigma]={'global':estimate(a,other),'blocks':[estimate(u,v) for u,v in zip(tiles(a),tiles(other))]}
        print(p.name,t['white'],t['capture'][:3],[v['global'][:2] for v in out['fits'].values() if v['global']],flush=True)
        focus.append(out)
    return dict(base=base,scales=scales,observations=focus)
if __name__=='__main__':
    d=Path(sys.argv[1])
    photos=sorted(d.glob('*.3FR'))
    result=evaluate(photos)
    if len(photos)==6:(d/'field.json').write_text(json.dumps(result,indent=2)+'\n')
