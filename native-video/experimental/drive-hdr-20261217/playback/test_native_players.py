"""A/B the exact P/R source trees on decoded local planes with real DPC."""
import ctypes as C
import importlib.util,json,sys,hashlib,subprocess,tempfile
from pathlib import Path
import numpy as np
from build_players import BASE,HERE,ROOT,OLD,ROLL,staged,digest
from fixtures import LOCAL,REC,sha
from test_compact import NAMES,frames,ARCHIVE,SOURCES
from guard import one

SPEC=importlib.util.spec_from_file_location('crosscheck',REC/'audit-hdr/photo_bridge.py')
pb=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(pb)
SITES=np.array(sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0])),'u4')
assert len(SITES)==5091
W,H=3888,2912


def ptr(a):
    return None if a is None else a.ctypes.data


class Player:
    def __init__(self,tag,d,curve,extra=None):
        d.mkdir()
        src=d/'src'
        original=staged(tag,src,curve)
        if extra: extra(src)
        else:
            spec=json.loads((BASE/'players.json').read_text())[tag]
            files={**spec['source'],**spec['headers']} if curve else original['sources']
            assert all(digest(src/key)==val for key,val in files.items())
        sample=(src/'prr_play.c').read_text()
        pool=sample[sample.index('struct render_job {'):sample.index('static void *read_fn')]
        source=one((HERE/'native_probe.inc').read_text(),'/* @render@ */',pool)
        harness=d/'test.c'
        harness.write_text(source)
        target=d/'test.dylib'
        subprocess.run(['clang','-Wall','-Wextra','-Werror','-std=c11','-O2','-D_DARWIN_C_SOURCE',
            '-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA','-I',src,'-dynamiclib',harness,
            src/'prr_view.c',src/'oem_spotmap.c',*(['-DHDR',src/'hdr_frame.c'] if tag=='R' else []),
            '-o',target],check=True)
        self.lib=lib=C.CDLL(str(target))
        a,b=C.c_void_p,C.c_int
        lib.init.argtypes=[a,b];lib.init.restype=None
        lib.paint.argtypes=[a,a,b,a,a,a,b,a];lib.paint.restype=C.c_uint
        lib.repair.argtypes=[a];lib.repair.restype=C.c_uint
        lib.finish.argtypes=[];lib.finish.restype=None
        lib.init(ptr(SITES),len(SITES))
        self.hdr=tag=='R'
        self.tag=tag
        self.rgb,self.base,self.gain=[np.empty((H//4,W//4,3),'u1') for _ in range(3)]
        self.time=np.zeros(3,'u8')
        self.stats=[]

    def paint(self,raw,meta,scale=8,skip=False,hdr=None):
        if hdr is None: hdr=self.hdr
        assert raw.shape==(H,3968) and raw.flags.c_contiguous and raw.dtype=='u2'
        assert meta.shape==(12,) and meta.flags.c_contiguous and meta.dtype=='f4'
        shape=(H//scale,W//scale,3)
        def buf(a):return a.ravel()[:shape[0]*shape[1]*3].reshape(shape)
        rgb=buf(self.rgb)
        base=buf(self.base) if hdr else None
        gain=buf(self.gain) if hdr else None
        n=self.lib.paint(ptr(raw),ptr(meta),scale,ptr(rgb),ptr(base),ptr(gain),skip,ptr(self.time))
        if not skip:self.stats.append([scale,*self.time.tolist()])
        return rgb,base,gain,n

    def metrics(self):
        out={}
        a=np.array(self.stats)
        for scale in [8,4]:
            values=a[a[:,0]==scale,1:]/1e6
            if not len(values):continue
            out[scale]=dict(n=len(values),median=np.median(values,axis=0).round(5).tolist(),
                total_median=round(float(np.median(values.sum(axis=1))),5),
                total_p95=round(float(np.percentile(values.sum(axis=1),95)),5))
        return out


def c2(x):
    v=np.maximum(.5,x)
    return np.where(x>.5,1-(3*v-1)/(4*v-1)**2,x)


def reference(linear):
    p=linear.max(axis=-1,keepdims=True)
    h=np.maximum(0.5,p)
    base=c2(h)
    full=np.where(h>12.,8.+8.*c2((h-8.)/8.),h)
    gain=np.clip(np.log2(full/base)/4,0,1)
    return np.maximum(linear,0)*(base/h),gain


def code_sdr(rgb):
    t,_=reference(rgb)
    x=np.clip(np.rint(t*4095)/4095,0,1)
    return np.rint(np.where(x<=.0031308,x*12.92,1.055*x**(1/2.4)-.055)*255)


def down(rgb):
    return rgb.reshape(364,2,486,2,3).mean(axis=(1,3))


def diff(a,b):
    v=np.abs(a.astype('f4')-b)
    return dict(max=round(float(v.max()),5),p99=round(float(np.percentile(v,99)),5),
                mean=round(float(np.mean(v)),7))


def compare(rgb,b,g,expected,linear):
    base,gain=reference(linear)
    rec=diff(b,np.rint(255*base**(1/2.2)))
    gains=diff(g,np.rint(255*gain))
    sdr=diff(rgb,expected)
    assert max(rec['max'],gains['max'],sdr['max'])<=1,(rec,gains,sdr)
    assert (g==g[...,0:1]).all()
    delivered=pb.ref(b.astype('f4')/255,g.astype('f4')/255,3.)
    ideal=pb.hlg(pb.mul(base,pb.M)*np.exp2(gain*3-3))
    hdr=diff(delivered*1023,ideal*1023)
    assert hdr['p99']<3.,hdr
    return dict(sdr8=sdr,base8=rec,gain8=gains,hlg10=hdr)


def exact(ref,pair,raw,meta,corrected,scale):
    # Full repair and sparse rerender must agree in both scalar tail and vector body.
    golden=[a.copy() for a in pair[:3]]
    result=ref.paint(corrected,meta,scale,skip=True,hdr=scale==8)
    for a,b in zip(golden,result[:3]):
        if b is not None:assert np.array_equal(a,b),(scale,diff(a,b))
    return golden


def matching(a,b):
    def y10(f):
        x=pb.ref(f[1].astype('f4')/255,f[2].astype('f4')/255,3.)
        assert np.isfinite(x).all() and x.min()>=0 and x.max()<=1.00001
        return (.2627*x[...,0]+.678*x[...,1]+.0593*x[...,2])*1023
    def y8(x):
        return .2126*x[...,0]+.7152*x[...,1]+.0722*x[...,2]
    s=y8(a[0])-y8(down(b[0]))
    h=y10(a)-y10(b).reshape(364,2,486,2).mean((1,3))
    return s,h

def transition(a):
    v=np.abs(a)
    return dict(signed_mean=round(float(a.mean()),6),absolute_mean=round(float(v.mean()),6),
        signed_median=round(float(np.median(a)),6),p99=round(float(np.percentile(v,99)),6),
        maximum=round(float(v.max()),6))

def detailed(players,raw,plane,meta,frame,index,repairs,legacy):
    p,r=players['P'],players['R']
    linear=raw.copy()
    assert p.lib.repair(ptr(linear))==repairs
    corrected=np.zeros_like(plane);corrected[:,:W]=linear
    motion=exact(r,frame,raw,meta,corrected,8)
    rgb4=p.paint(plane,meta,4)
    detail=r.paint(plane,meta,4)
    assert rgb4[3]==detail[3]==repairs and np.array_equal(rgb4[0],detail[0])
    full=exact(r,detail,raw,meta,corrected,4)
    p3,rgb,q=pb.scene_values(linear,meta)
    safe,fade=pb.guard(p3,rgb,q)
    protected=rgb+(rgb.max(-1,keepdims=True)-rgb)*fade[...,None]
    rgb4=code_sdr(protected)
    special=(q[...,3].reshape(364,2,486,2).max((1,3))>64512)
    rgb8=code_sdr(down(rgb))
    rgb8[special]=np.floor(down(rgb4)[special]+.5)
    res=dict(index=index,repairs=repairs,affected=int(special.sum()),protected=int((fade>0).sum()),
             motion=compare(*motion,rgb8,down(safe)),still=compare(*full,rgb4,safe))
    # Compare the visible 8x image to a matched 2x average of 4x pause.
    # This includes inevitable nonlinear sampling differences at edges.
    before=[v.copy() for v in legacy[:3]]
    old=players['C9'].paint(plane,meta,4)
    baseline=players['D2'].paint(plane,meta,4)
    assert np.array_equal(baseline[0],old[0]) and baseline[3]==old[3]==repairs
    now=matching(motion,full)
    prior=matching(before,old)
    for name,v,u in zip(('switch_sdr8','switch_hdr10'),now,prior):
        res[name]=dict(current=transition(v),prior=transition(u),added=transition(v-u))
        assert np.isfinite(v).all() and np.isfinite(u).all()
    return res


def run_all(players,clips):
    raster=np.zeros((H,3968),'u2')
    scores={}
    for name in clips:
        chain=hashlib.sha256()
        rs=0
        rows=[r for r in ARCHIVE['frames'] if r['clip']==name]
        scores[name]=dict(frames=0,quality=[])
        for k,index,raw,meta in frames.sequence(name):
            raster[:,:W]=raw
            order=list(players)
            shift=k%len(order)
            order=order[shift:]+order[:shift]
            out={key:players[key].paint(raster,meta) for key in order}
            before=rows[k]
            assert before['index']==index and k==before['seq']
            for key,field in enumerate(('sdr','base','gain')):
                assert sha(out['C9'][key])==before[field]
                chain.update(out['R'][key])
            assert np.array_equal(out['P'][0],out['R'][0])
            assert np.array_equal(out['D2'][0],out['C9'][0])
            assert all(result[3]==before['repairs'] for result in out.values())
            assert (out['R'][2]==out['R'][2][...,0:1]).all()
            rs+=before['repairs']
            scores[name]['frames']+=1
            if k in (0,45,89):
                result=detailed(players,raw,raster,meta,out['R'],index,before['repairs'],out['C9'])
                scores[name]['quality'].append(result)
                print(name,k,'motion/still max:',result['motion']['hlg10']['max'],
                      result['still']['hlg10']['max'],flush=True)
        scores[name].update(repaired=rs,chain=chain.hexdigest(),source=digest(SOURCES/name/'fullspeed.mov'))
        assert scores[name]['frames']==90
    return scores


def run():
    with tempfile.TemporaryDirectory(dir=BASE) as t:
        d=Path(t)
        players={key:Player(tag,d/key,enabled) for key,tag,enabled in
                [('P','P',True),('R','R',True),('D2','P',False),('C9','R',False)]}
        try:
            scores=run_all(players,NAMES)
            summary=dict(scope='Desktop AArch64. Same decoded Bayer, three workers each. Time excludes MOV, decoder, player writes, window and panel. Motion at every index including each last frame by harness; static separate.',
                clips=scores,source_curve=digest(ROLL),binaries={
                tag:digest(BASE/tag/'release-player') for tag in ('P','R')},
                timing_ms='[render,DPC,optional static HDR] median and combined median/p95. 8 motion, 4 static.',
                timing={k:player.metrics() for k,player in players.items()})
            (BASE/'matched.json').write_text(json.dumps(summary,indent=2)+'\n')
            print(summary['timing'])
        finally:
            for player in players.values():player.lib.finish()


if __name__=='__main__':
    run()

