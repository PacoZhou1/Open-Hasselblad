"""A sensitivity sweep on archived, decoded tiles. Results are estimates, not a capture comparison."""
import ctypes as c, numpy as np, json,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
EX=HERE.parent
L=HERE.parents[2]/'local-verification'
C=L/'quality-20261214'
D=L/'full50-20261214'
def link():
    subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O3','-dynamiclib',
      '-I',EX/'x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder',
      '-I',EX/'30fps-fix-20261117h/histogram/fused-prototype-i','-I',C/'release2/30',
      HERE/'replay.c','-o',C/'replay.dylib'],check=True)
    fn=c.CDLL(str(C/'replay.dylib')).replay
    fn.argtypes=[c.c_uint,c.c_void_p,c.c_void_p,c.c_size_t]
    fn.restype=None
    return fn
def scores(x,y):
    # First two frames only for independent scene masks. Avoid tile borders.
    xx=x[:2].astype(np.float32).mean(0)
    m=xx[...,4:-4,12:-12]
    ref=np.array([xx[...,4:-4,10:-14],xx[...,4:-4,14:-10],xx[...,2:-6,12:-12],xx[...,6:-2,12:-12]])
    sigma=np.sqrt(55**2+np.maximum(0,m-256)*8)
    static=np.abs(x[-1,...,4:-4,12:-12].astype(float)-x[2,...,4:-4,12:-12])<sigma*5
    flat=(np.ptp(ref,0)<2.6*sigma)&(m<2048)&static
    strength=np.abs(ref[0]-ref[1])/sigma
    medium=(m<8192)&(strength>=3)&(strength<8)&static
    strong=(m<8192)&(strength>=8)&static
    def stats(a):
        z=a[2:].astype(np.float32)
        d=np.diff(z[...,4:-4,12:-12],axis=0)[:,flat]
        assert d.size>0
        delta=np.abs(z[...,4:-4,14:-10].mean(0)-z[...,4:-4,10:-14].mean(0))
        return [np.median(abs(d-np.median(d)))*1.04836,np.sqrt(np.mean(d*d)/2),
                *[delta[k].mean() if k.sum()>250 else np.nan for k in (medium,strong)]]
    base=stats(x)
    effect=stats(y)
    changes=100*(np.array(effect)/base-1)
    return {'masks':[int(k.sum()) for k in (flat,medium,strong)],
            'noise_before_after':[float(base[0]),float(effect[0])],
            **dict(zip(['mad_pct','rms_pct','edge_medium_pct','edge_strong_pct'],
                 [round(float(q),3) if np.isfinite(q) else None for q in changes]))}
def run():
    fn=link()
    result={}
    for f in sorted(D.glob('*.npy')):
        x=np.ascontiguousarray(np.load(f))
        assert x.dtype==np.uint16 and x.ndim==4 and x.shape[-1]==128
        y=np.empty_like(x)
        checks={}
        for iso in (100,400,800,1600,3200,6400,12672):
            fn(iso,x.ctypes.data,y.ctypes.data,x.size)
            diff=y.astype(np.int32)-x
            assert not np.any(diff[x>=8192])
            if iso<800:assert not np.any(diff)
            checks[iso]={'mean_delta':float(diff.mean()),'peak':int(np.max(abs(diff))),
                'samples_changed_pct':round(float(100*np.mean(diff!=0)),2),**scores(x,y)}
        result[f.stem]=checks
        print(f.stem,[(k,checks[k]['mad_pct'],checks[k]['rms_pct'],checks[k]['edge_medium_pct'],checks[k]['edge_strong_pct']) for k in (1600,6400)])
    (C/'replay.json').write_text(json.dumps(result,indent=2,allow_nan=False))
if __name__=='__main__':run()
