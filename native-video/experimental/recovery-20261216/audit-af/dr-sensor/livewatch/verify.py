"""Host replay of the candidate. No full frames are written to disk."""
from evidence import ROOT,HERE,LOCAL,OUT,R,sha
from pathlib import Path
import ctypes as ct
import tempfile
import os
import subprocess
import json
import sys
import time
import numpy as np

sys.path.insert(0,str(HERE.parent))
from afternoon import DATA,validate,frames,NAMES
from guard_sequence import check
import photo_bridge as pb

W,H=486,364
N=W*H
SRC=R/'player-detail/src'


class Live:
    def __init__(self,path):
        target=path/'kernel.dylib'
        subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O3','-dynamiclib',
                        '-I',SRC,HERE/'livewatch.c','-o',target],cwd=path,
                       env=dict(os.environ,TMPDIR=str(path),CLANG_MODULE_CACHE_PATH=str(path/'cache')),check=True)
        lib=ct.CDLL(str(target))
        vp,sz,integer=ct.c_void_p,ct.c_size_t,ct.c_int
        lib.lw_lut.restype=None
        lib.lw_lut.argtypes=[vp]
        lib.lw_sample.argtypes=[vp,integer,sz,vp,sz,integer]
        lib.lw_render.argtypes=[vp,sz,vp,vp,sz,vp]
        self.lib=lib
        self.lut=np.empty(65536,'u1')
        lib.lw_lut(self.lut.ctypes.data)
        self.phase=np.empty((H,W,4),'<u2')
        self.buf=np.empty(N*4,'u1')

    def sample(self,raw,n):
        assert raw.dtype=='<u2' and raw.flags.c_contiguous
        assert self.lib.lw_sample(raw.ctypes.data,raw.shape[1],raw.size,
                                 self.phase.ctypes.data,self.phase.size,n)==0

    def render(self,p):
        assert p.dtype=='<f4' and p.flags.c_contiguous and len(p)==12
        assert self.lib.lw_render(self.phase.ctypes.data,self.phase.size,p.ctypes.data,
                                 self.buf.ctypes.data,self.buf.size,self.lut.ctypes.data)==0
        return self.buf[:3*N].reshape(H,W,3),self.buf[3*N:].reshape(H,W)

def reference(raw,n):
    rows={2:[4,3],4:[2,1,6,5],8:list(range(8))}[n]
    phase=np.zeros((H,W,4),np.int32)
    for y in rows:
        for x in range(2):
            line=raw[y::8,x:3888:2]
            phase[...,2*(y%2)+x]+=line.reshape(H,W,4).sum(axis=2,dtype='i4')
    return ((phase+n)//(n*2)).astype('u2')


def baseline(q,p):
    r,g1,g2,b=np.moveaxis(q.astype('f8'),-1,0)
    rgb=np.stack([r,(g1+g2)*.5,b],-1)
    xyz=pb.mul((rgb-256.)/65279.*[p[0]*p[11],p[11],p[1]*p[11]],p[2:11].reshape(3,3))
    x,fade=pb.guard(pb.mul(xyz,pb.TO_P3),pb.mul(xyz,pb.TO_709),np.sort(q.astype('f8'),axis=-1))
    base,gain,over=pb.encode(x)
    return (np.rint(base*255).astype('u1'),np.rint(gain[...,0]*255).astype('u1'),x,over)


def identity(live,raw,p):
    rows=[]
    for n in [8,4,2]:
        expected=reference(raw,n)
        live.sample(raw,n)
        assert np.array_equal(live.phase,expected)
        b,g=live.render(p)
        base,gain,x,over=baseline(expected,p)
        be=abs(base.astype('i2')-b)
        ge=abs(gain.astype('i2')-g)
        mx=int(be.max());mg=int(ge.max())
        assert mx<=2 and mg<=1,(mx,mg)
        rows.append(dict(rows=n,base_max_code=mx,gain_max_code=mg,
                         base_mae=float(be.mean()),gain_mae=float(ge.mean())))
    return rows

def timing(live):
    sources=[]
    for path in sorted((LOCAL/'rawpair-20261017').glob('rawpair_*/preprocessed.u16')):
        info=json.loads((path.parent/'pair.json').read_text())
        assert info['dst_stride_px']==3968 and info['processed_bytes']==23109632 and info['error']==0
        raw=np.fromfile(path,'<u2').reshape(2912,3968)
        # Only WB is supplied for these raw pairs. Matrix and unit gain are
        # controlled fixture values, not independently measured exposure.
        p=np.array([*info['wb'],.7141116,.1032353,.1331231,.2757776,.8515739,
                    -.1273514,.1016372,-.420501,1.407694,1.],dtype='f4')
        test=identity(live,raw,p)
        for row in test:
            n=row['rows']
            iterations=[]
            for i in range(49):
                t0=time.perf_counter_ns()
                live.sample(raw,n)
                t1=time.perf_counter_ns()
                live.render(p)
                t2=time.perf_counter_ns()
                if i:iterations.append([(t1-t0)/1e6,(t2-t1)/1e6])
            row['sample_ms'],row['render_ms']=np.percentile(iterations,[50,95],axis=0).T.round(4).tolist()
        sources.append(dict(pair=path.parent.name,source_sha=sha(raw.tobytes()),test=test))
    assert len(sources)==2
    q,pair=live.phase,live.buf
    assert live.lib.lw_sample(raw.ctypes.data,3968,raw.size-1,q.ctypes.data,q.size,8)<0
    assert live.lib.lw_sample(raw.ctypes.data,3968,raw.size,q.ctypes.data,q.size-1,8)<0
    for invalid in [float('nan'),-1,0,1025.]:
        p[-1]=invalid
        assert live.lib.lw_render(q.ctypes.data,q.size,p.ctypes.data,pair.ctypes.data,
                                  pair.size,live.lut.ctypes.data)<0
    return sources


def scene_test(live):
    output=[]
    for clip in NAMES:
        d=DATA/clip
        ids,_=validate(d)
        for i,raw,p in frames(d/'subset.mov',ids):
            assert p.dtype=='<f4' and np.isfinite(p).all()
            live.sample(raw,8)
            b,g=live.render(p)
            q=reference(raw,8)
            assert np.array_equal(q,live.phase)
            base,gain,x,over=baseline(q,p)
            be=int(np.abs(base.astype('i2')-b).max())
            ge=int(np.abs(gain.astype('i2')-g).max())
            assert be<=2 and ge<=1,(be,ge)
            # Valid signal at least 2% away from clipping, measured over all
            # 64 sites in the 8x8 footprint of the candidate monitor image.
            high=x.max(-1)
            safe=(raw.reshape(H,8,W,8).max(axis=(1,3))<256+.98*65279)
            eligible=safe&(x.min(-1)>=0)&(high>1)&~over
            n=int(eligible.sum())
            relative=None
            if n:
                recovered=(b[eligible].astype('f8')/255)**2.2 * np.exp2(g[eligible,None].astype('f8')*4/255)
                relative=float(np.percentile(np.max(abs(recovered-x[eligible]),-1)/high[eligible],99)*100)
            output.append(dict(clip=clip,index=i,bright_retained=n,base_max_code=be,gain_max_code=ge,
                bright_recovery_p99_pct=relative,over_4ev=int(over.sum()),gain_nonzero=int((g>0).sum())))
    return output

def percentiles(h):
    q=np.cumsum(h)
    return [int(np.searchsorted(q,p*q[-1])) for p in (.5,.95,.99,.999,1)]


def sequence(live,key):
    d=DATA/key
    ids=check(d)
    modes=(4,2)
    channels=['base','gain','temporal_gain_error']
    curves={n:{k:np.zeros(511,dtype='i8') for k in channels} for n in modes}
    counts={n:dict(positive=0,missed=0,spurious=0,above_quarter=0) for n in modes}
    previous={}
    frame_times=[]
    for i,raw,p in frames(d/'fullspeed.mov',ids):
        t=time.perf_counter_ns()
        live.sample(raw,8)
        t1=time.perf_counter_ns()
        b,g=live.render(p)
        frame_times.append([(t1-t)/1e6,(time.perf_counter_ns()-t1)/1e6])
        b=b.astype('i2')
        g=g.astype('i2')
        bright=g>=20
        for n in modes:
            live.sample(raw,n)
            v,z=live.render(p)
            err=z-g
            row=counts[n]
            row['positive']+=int(bright.sum())
            row['missed']+=int((bright&(z<20)).sum())
            row['spurious']+=int((~bright&(z>=20)).sum())
            row['above_quarter']+=int((np.abs(err)>=16).sum())
            def collect(k,a):curves[n][k][:]+=np.bincount(np.abs(a).ravel(),minlength=511)
            collect('base',v-b)
            collect('gain',err)
            if n in previous:collect('temporal_gain_error',err-previous[n])
            previous[n]=err
    assert len(frame_times)==90
    for n in modes:
        row=counts[n]
        row['missed_pct_among_positive']=round(100*row['missed']/max(1,row['positive']),4)
        row['quarter_stop_mismatch_pct']=round(100*row['above_quarter']/(90*N),5)
        for k in channels:row[k+'_percentiles']=percentiles(curves[n][k])
    return dict(clip=key,first=ids[0],last=ids[-1],modes=counts,
        host_sample_render_ms_median_p95=np.percentile(frame_times,[50,95],axis=0).round(4).tolist())


if __name__=='__main__':
    OUT.mkdir(exist_ok=True,parents=True)
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        live=Live(Path(d))
        if '--timing' in sys.argv:
            result=dict(scope='Apple arm64 host; 48 warm runs per mode, median/p95 ms. Archived pre-encode planes. Fixed matrix and unit gain for stored WB. Not camera timing.',results=timing(live))
            name='timing.json'
        elif '--series' in sys.argv:
            result=dict(scope='90 consecutive decoded samples per clip. Compare sparse to full 8x8; '
                        'absolute 8-bit code error. Gain codes 16 ~= 0.251 stop. '
                        'Positive = gain code >=20. Temporal error is change in signed gain difference.',
                        percentiles=[50,95,99,99.9,100],clips=[sequence(live,k) for k in ('144643','145619','172827','174240')])
            name='series.json'
        else:
            result=dict(scope='24 isolated decoded samples. Nominal 4-stop decode recovery, not panel output.',
                kernel=sha((HERE/'livewatch.c').read_bytes()),scene=scene_test(live))
            name='scene.json'
        (OUT/name).write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
        print(name)
