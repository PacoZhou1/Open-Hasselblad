"""Offline A9 same-Bayer motion/pause comparison and DCTL range audit."""
import ctypes as ct
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import tarfile
import tempfile

import cv2
import numpy as np
from photo_bridge import HERE, OUT, ROOT, DEC, compact, scene_values, sha

E = OUT.parent
SRC = E/'player-motion/src'
MOTION = E/'device/20261216a6/motion50'
POST = HERE.parent/'post'
W,H = 3888,2912
LUMA = np.array([.2126,.7152,.0722],dtype='f4')


def pin():
    d = E/'20261216a9/release'
    m = json.loads((d/'manifest.json').read_text())
    receipt = json.loads((SRC.parent/'receipt.json').read_text())
    assert 'motion8-pause4' in m['extra']['playback']
    assert receipt['pair'] and receipt['guard'] and receipt['compact']
    assert all(sha(SRC/k)==v for k,v in receipt['sources'].items())
    assert sha(SRC/'display_shoulder.h')==receipt['display_hash']
    with tarfile.open(d/'x2v-20261216a9-package.tar','r') as a:
        data = a.extractfile('payload'+m['player']).read()
        assert hashlib.sha256(data).hexdigest()==m['files'][m['player']]==sha(E/'player')
        assert b'--compact-motion' in data and b'X2V player OEM sites' in data
    return dict(a9_player=sha(E/'player'),display_shoulder=receipt['display_hash'],
                view=sha(SRC/'prr_view.c'),display_dpc=sha(SRC/'display_dpc.h'),
                dctls={p.name:sha(p) for p in sorted(POST.glob('*.dctl'))})


class Renderer:
    def __init__(self,tmp,no_fade=False,src=SRC):
        lib = tmp/('no-fade.dylib' if no_fade else ('pause.dylib' if src==SRC else 'matched.dylib'))
        flags=[]
        if no_fade:
            # Negative control: remove *only* adaptive neutralization, keeping
            # the same ratio shoulder, DPC, gain, matrix and quantizer.
            source=(SRC/'display_shoulder.h').read_text()
            a='float t=dr_fade(rgb,x,sums,norm);'
            b='const float32x4_t white='
            assert source.count(a)==source.count(b)==1
            path=tmp/'negative-control.h'
            path.write_text(source.replace(a,'float t=0;').replace(b,'t=vdupq_n_f32(0.f); '+b))
            flags=['-include','stdint.h','-include',path]
        subprocess.run(['clang','-O2','-std=c11','-dynamiclib','-DX2V_LOCAL_DPC',
                        '-DX2V_GALLERY_METADATA',*flags,'-I',src,'-I',POST,HERE/'pause_view.c',
                        src/'prr_view.c',src/'oem_spotmap.c','-o',lib],
                       env=dict(os.environ,TMPDIR=str(tmp)),check=True)
        self.lib = ct.CDLL(str(lib))
        self.lib.preview.restype = ct.c_int
        self.lib.preview.argtypes = [ct.c_void_p]*3+[ct.c_size_t,ct.c_uint,ct.c_void_p]
        self.lib.curve.restype = None
        self.lib.curve.argtypes = [ct.c_void_p]*2+[ct.c_int]*2
        private = ROOT/'local-verification/shutter-20261213/private/col-projected.json'
        self.sites = np.array(sorted(set(json.loads(private.read_text())[0])),dtype='u4')
        assert self.sites.size == 5091

    def draw(self,raw,p,s):
        assert raw.flags.c_contiguous and raw.dtype=='<u2' and raw.shape==(H,W)
        assert p.flags.c_contiguous and p.dtype=='<f4' and p.shape==(12,) and s in [4,8]
        out = np.empty((H//s,W//s,3),'u1')
        n = self.lib.preview(raw.ctypes.data,p.ctypes.data,self.sites.ctypes.data,
                             self.sites.size,s,out.ctypes.data)
        assert n>=0
        return out,n

    def curve(self,x,inverse=False):
        x = np.ascontiguousarray(x,'f4')
        assert x.size%3==0
        y = np.empty_like(x)
        self.lib.curve(x.ctypes.data,y.ctypes.data,x.size,int(inverse))
        assert np.isfinite(y).all()
        return y


def frames(movie,indices,expected=None):
    b = movie.read_bytes()
    at = b.rindex(b'co64')
    n, = struct.unpack_from('>I',b,at+8)
    assert n==len(indices) and b'prrf' in b and b'aprn' in b
    offsets = struct.unpack_from('>'+str(n)+'Q',b,at+12)
    cmd = [DEC,'-v','error','-xerror','-threads','4','-i',movie,'-frames:v',str(n),
           '-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as ff:
        try:
            for k,(index,off) in enumerate(zip(indices,offsets)):
                data = ff.stdout.read(W*H*2)
                assert len(data)==W*H*2
                if index is None: continue
                if expected and expected[str(index)]:
                    assert hashlib.sha256(data).hexdigest()==expected[str(index)]['sha']
                head = b[off:off+76]
                assert head[4:8]==b'prrf' and struct.unpack_from('>HH',head,16)==(W,H)
                assert struct.unpack_from('>H',head,26)[0]==65279
                raw = np.frombuffer(data,'<u2').reshape(H,W)
                p = np.array(struct.unpack_from('>12f',head,28),dtype='f4')
                yield index,raw,p
            assert not ff.stdout.read(1) and ff.wait(timeout=5)==0
        finally:
            if ff.poll() is None: ff.kill()


def pct(m):
    return round(float(np.mean(m))*100,6)


def maximum(v):
    return round(float(np.max(v)),5)


def stats(delta):
    y = delta@LUMA
    c = np.ptp(delta,axis=-1)
    return dict(mean_rgb=np.round(delta.astype('f8').mean(axis=(0,1)),4).tolist(),
                mean_luma=round(float(y.mean()),4),abs_luma_p99=round(float(np.percentile(abs(y),99)),4),
                abs_luma_max=maximum(abs(y)),chroma_p99=round(float(np.percentile(c,99)),4),
                chroma_max=maximum(c),abs_luma_gt8_pct=pct(abs(y)>8),chroma_gt8_pct=pct(c>8))


def common(pause,motion):
    return cv2.resize(pause.astype('f4'),(W//8,H//8),interpolation=cv2.INTER_AREA)-motion


def display_error(motion,pause):
    # Model the same RGB888 images, aspect-fit to an integer active area;
    # bilinear sampling is a comparison model, not an LCD measurement.
    a,b=[cv2.resize(v,(1024,767),interpolation=cv2.INTER_LINEAR).astype('f4')
         for v in (motion,pause)]
    delta=b-a
    y=abs(delta@LUMA)
    chroma=np.ptp(delta,axis=-1)
    # Three equally spaced display intervals. The optional handoff affects
    # only intermediate presentations, never the final paused image.
    prior=a
    step_y=np.zeros_like(y)
    step_c=np.zeros_like(y)
    for num in (1,2,3):
        value=np.rint(a+(num/3)*delta)
        step_y=np.maximum(step_y,abs((value-prior)@LUMA))
        step_c=np.maximum(step_c,np.ptp(value-prior,axis=-1))
        prior=value
    assert np.array_equal(prior,b)
    return dict(one_step_y_max=maximum(y),one_step_chroma_max=maximum(chroma),
                one_step_y_gt16_pct=pct(y>16),one_step_chroma_gt16_pct=pct(chroma>16),
                three_step_y_max=maximum(step_y),three_step_chroma_max=maximum(step_c),
                three_step_y_gt16_pct=pct(step_y>16),three_step_chroma_gt16_pct=pct(step_c>16))


def domain(r,linear):
    v=linear.astype('f4')
    log=r.curve(v)
    back=r.curve(log,True)
    err=np.max(abs(back-v)/np.maximum(abs(v),1))
    assert err<4e-6
    neg=(log.min(-1)<0)
    hi=(log.max(-1)>1)
    # A bounded intermediate has a materially different round trip. Count
    # excursion first; this is not a measurement of a particular NLE's clamp.
    bounded=r.curve(np.clip(log,0,1),True)
    return dict(linear_min=round(float(v.min()),6),linear_max=maximum(v),
                linear_gt1_pct=pct(v.max(-1)>1),linear_negative_pct=pct(v.min(-1)<0),
                log_min=round(float(log.min()),6),log_max=maximum(log),
                log_lt0_pixels_pct=pct(neg),log_gt1_pixels_pct=pct(hi),
                log_lt0_components_pct=pct(log<0),
                float_roundtrip_relative_error=float(err),
                clip_roundtrip_max_abs=maximum(abs(bounded-v)))


def compare(idx,raw,p,view,control):
    before=hashlib.sha256(raw).hexdigest()
    a,na=view.draw(raw,p,8); b,nb=view.draw(raw,p,4)
    a0,n0=control.draw(raw,p,8); b0,n1=control.draw(raw,p,4)
    assert na==nb==n0==n1 and hashlib.sha256(raw).hexdigest()==before
    d=common(b,a)
    d0=common(b0,a0)
    y=abs(d@LUMA)
    iy,ix=np.unravel_index(np.argmax(y),y.shape)
    tile=raw[iy*8:iy*8+8,ix*8:ix*8+8]
    near=raw.reshape(H//8,8,W//8,8).max(axis=(1,3))>=64512
    active=np.any(abs(d-d0)>.01,axis=-1)
    assert not (active & ~near).any()
    _,linear,_=scene_values(raw,p)
    spot=dict(x=int(ix),y=int(iy),raw_peak=int(tile.max()),raw_min=int(tile.min()),
              motion_rgb=a[iy,ix].tolist(),pause_rgb=b[2*iy:2*iy+2,2*ix:2*ix+2].tolist(),
              y_delta=round(float(d[iy,ix]@LUMA),4),y_delta_without_fade=round(float(d0[iy,ix]@LUMA),4))
    return dict(index=idx,decoded_sha256=before,wb=p[:2].tolist(),gain=float(p[11]),
                dpc_patches=na,transfer=domain(view,linear),worst_luma_cell=spot,
                common_grid=stats(d),common_grid_no_fade=stats(d0),
                transition_delta_due_to_fade_pct=pct(active),near_top_pct=pct(near),
                fade_effect=stats(d-d0),lowpass_8x8=stats(cv2.blur(d,(8,8))),
                screen_model=display_error(a,b))


def main():
    result=dict(scope='A9 view/DPC compiled for Mac. Same-frame RGB, no hardware decoder, live Qt, display, NLE or sensor validation.',
                pins=pin(),dpc_sites=5091,clips={})
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT)as name:
        tmp=Path(name)
        r=Renderer(tmp);c=Renderer(tmp,True)
        result['log01_inverse']=r.curve([0.,.2783958316,1.],True).tolist()
        result['anchors_0_18_100']=r.curve([0.,.18,1.]).tolist()
        out=result['clips']
        path=MOTION/'frames-subset.mov'
        e=json.loads((MOTION/'optical.json').read_text())['frames']
        original=sha(path)
        out['motion50']=[compare(i,x,p,r,c) for i,x,p in frames(path,list(map(int,e)),e)]
        assert sha(path)==original
        print('motion50',out['motion50'][1],flush=True)
        for take in ('roomref','roomnew','roomfir'):
            src=ROOT/'local-verification/remaining-20261214'/take
            partial=next(src.glob('*.part'))
            saved=sha(partial)
            folder=tmp/take;folder.mkdir()
            for k in ['clip','size','tail','meta.json',partial.name]:
                (folder/k).write_bytes((src/k).read_bytes())
            with compact(folder,12) as (movie,n):
                assert n==12
                indices=[i if i in (0,5,11) else None for i in range(n)]
                out[take]=[compare(i,x,p,r,c) for i,x,p in frames(movie,indices)]
            assert sha(partial)==saved
            print(take,out[take][0]['worst_luma_cell'],flush=True)
        (OUT/'pause-check.json').write_text(json.dumps(result,indent=2)+'\n')


if __name__=='__main__':main()
