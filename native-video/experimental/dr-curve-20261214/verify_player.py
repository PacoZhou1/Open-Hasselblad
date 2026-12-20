"""A/B actual 13b C renderer and shoulder variant, host only. No media writes."""
import ctypes
import json
import struct
import subprocess
import time

import numpy as np
from PIL import Image, ImageDraw, ImageFont

from candidate import OUT, PLAYER, K, check, h, shoulder, modified, HERE, phase_order
from display_audit import BASE, PRIV, read, encode, percent, W, H

WRAP = """
#include "prr_view.h"
void render(const uint16_t *a, const float *p, uint8_t *dst, int w, int h,
            int stride, int factor, int bayer, int start, int end) {
    struct prr_view view;
    struct prr_dec_meta m = {0};
    m.wb_red=p[0]; m.wb_blue=p[1]; m.gain=p[11]; m.bayer=(uint8_t)bayer;
    memcpy(m.matrix,p+2,9*sizeof(float));
    prr_view_setup(&view,&m,w,h,factor,0);
    prr_view_rows(&view,a,stride,dst,start,end);
}
"""


def compile_player(label, src, scalar=False):
    code = (src/'prr_view.c').read_text()
    if scalar:
        check(code.count('if (s == 4) {') == 1, 'scale-4 entry')
        code = code.replace('if (s == 4) {', 'if (0) {')
    code += '\n'+WRAP
    binary = OUT/(label+'.dylib')
    subprocess.run(['cc','-x','c','-std=c11','-O2','-DX2V_GALLERY_METADATA','-dynamiclib','-I',src,'-',
                    '-o',binary,'-lm'],text=True,input=code,check=True)
    fn = ctypes.CDLL(str(binary)).render
    fn.argtypes = [ctypes.c_void_p]*3 + [ctypes.c_int]*7
    fn.restype = None
    def draw(raw,p,output=None,factor=4,bayer=0,w=None,rows=None):
        hh,width = raw.shape
        w = w if w is not None else width
        if output is None:
            output = np.empty((hh//factor,w//factor,3),'u1')
        check(raw.dtype=='<u2' and p.dtype=='<f4' and p.shape==(12,) and
              raw.flags.c_contiguous and p.flags.c_contiguous and 0<w<=width and
              factor in (2,4,6) and output.shape==(hh//factor,w//factor,3) and
              output.dtype=='u1' and output.flags.c_contiguous,'bad input')
        start,end = rows or (0,hh//factor)
        check(0<=start<=end<=hh//factor,'row extent')
        fn(raw.ctypes.data,p.ctypes.data,output.ctypes.data,w,hh,width*2,
           factor,bayer,start,end)
        return output
    return draw


def quickcheck(legacy,new,scalar):
    """Ramps, arbitrary gains, all CFA orders; exercise vector tails, 4:3 padding and row slices."""
    rng=np.random.default_rng(14)
    worst=0
    runs=0
    for w in [32,44,132]:
        a=rng.integers(0,65536,(60,w+9),'u2')
        b=a.copy()
        for gain in [.1, 1., 8., 25.]:
            p=np.array([1.42,.93]+np.eye(3).ravel().tolist()+[gain],'<f4')
            for scale in [2,4,6]:
                for phase in range(4):
                    args=dict(factor=scale,w=w,bayer=phase)
                    x=new(a,p,**args)
                    y=scalar(a,p,**args)
                    z=np.zeros_like(x)
                    new(a,p,z,rows=(0,3),**args)
                    new(a,p,z,rows=(3,z.shape[0]),**args)
                    check(np.array_equal(x,z),'partial update')
                    worst=max(worst,int(np.max(abs(x.astype(int)-y))))
                    if gain==.1:
                        check(np.array_equal(x,legacy(a,p,**args)),'low exposure drift')
                    runs+=1
        check(np.array_equal(a,b),'raw mutated')
    check(worst<=1,'scalar/NEON mismatch')
    return {'renders':runs,'worst_neon_scalar_code_delta':worst}


def colour_lights(legacy,new,scalar):
    # The synthetic chart uses both an identity matrix and the historic severe
    # high-ISO matrix. Isolates the all-four-phase gate from saturation handling.
    samples={'red':[65535,1200,1200,800],'blue':[1200,2600,2600,65535],
             'yellow':[65535,65535,65535,900],'cyan':[900,65535,65535,65535],
             'magenta':[65535,1500,1500,65535],'green':[900,65535,65535,700],
             'one_green_low':[65535,1000,65535,65535],'all_clipped':[65535]*4}
    vals=np.array(list(samples.values()),'<u2')
    # 4x32 Bayer, one colour per 4x4 cell. The saturated sample shares a vector
    # with three non-clipped samples to check mask isolation.
    raw=np.hstack([np.tile(row.reshape(2,2),(2,2)) for row in vals])
    p=np.array([1.,1.]+[0.]*9+[2.],'<f4')
    out=new(raw,p)[0]
    exp=np.stack((vals[:,0],(vals[:,1].astype(float)+vals[:,2])*.5,vals[:,3]),-1)
    exp=encode(shoulder((exp-256.)*2./65279.))
    check(np.max(abs(out[:-1].astype(int)-exp[:-1]))<=1 and np.all(out[-1]==255),
          'isolated channel falsely neutralized')
    check(out[0,0]>220 and out[0,1:].max()<60 and out[1,2]>220 and out[1,:2].max()<60
          and min(out[2,:2])>220 and out[2,2]<60,'RGB light colour lost')
    ref=BASE/'video-tools-20261110/exposure/m6400/first.mov'
    with ref.open('rb') as f:
        head=f.read(65536)
    wb=np.array(struct.unpack_from('>12f',head,head.index(b'prrf')+24),'<f4')
    warm=new(raw,wb)[0]
    check(np.array_equal(warm[-1],[255]*3),'saturated white gained WB cast')
    for i in range(len(vals)-1):
        isolated=np.tile(vals[i].reshape(2,2),(2,8))
        check(np.array_equal(new(isolated,wb)[0,0],warm[i]),'SIMD lane contamination')
    sigmas=np.arange(64000,65536,1,dtype='<u2')
    ramp=np.tile(sigmas.repeat(4),(4,1))
    val=new(ramp,wb)[0].astype('i2')
    check(np.max(np.abs(np.diff(val,axis=0)))<=1 and np.min(np.diff(val,axis=0))>=0,
          'white recovery discontinuity')
    for scale in [2,4,6]:
        for phase in range(4):
            colors=np.hstack([np.tile(row.reshape(2,2),(scale//2,scale//2)) for row in vals])
            x=new(colors,wb,factor=scale,bayer=phase)
            y=scalar(colors,wb,factor=scale,bayer=phase)
            check(np.max(abs(x.astype(int)-y))<=1 and np.all(x[0,-1]==255),'white guard factor')
    return {'unity_wb_2x_gain':dict(zip(samples,out.tolist())),
            'M6400_metadata':dict(zip(samples,warm.tolist())),
            'M6400_legacy_white':legacy(raw,wb)[0,-1].tolist(),
            'ramp_first':val[0].tolist(),'ramp_last':val[-1].tolist(),
            'max_step_code':int(abs(np.diff(val,axis=0)).max())}


def benchmark(a,p,legacy,new):
    # Alternate ordering; include both setup and actual pixel conversion, not file/decoder.
    buf=np.empty((H//4,W//4,3),'u1')
    t=[[],[]]
    for i in range(24):
        for j in [i%2,1-i%2]:
            start=time.perf_counter_ns()
            (legacy,new)[j](a,p,buf)
            elapsed=(time.perf_counter_ns()-start)*1e-6
            if i>=4:
                t[j].append(elapsed)
    return {'host_median_ms':[round(float(np.median(v)),4) for v in t],
            'host_p90_ms':[round(float(np.percentile(v,90)),4) for v in t]}


def dispersion(img,region):
    v=img[region].astype('f4')
    if not v.size:
        return None
    y=v[:,0]*.2126+v[:,1]*.7152+v[:,2]*.0722
    return {'luma_p5_p95':np.round(np.percentile(y,[5,95]),2).tolist(),
            'distinct_luma_8bit':np.unique(np.rint(y)).size}


def best_patch(old,new,mask):
    # Contrast boundary, not a crop of a pure blank field or a hand-picked detail:
    # centre a 240x144 patch as close as possible to 50% formerly white area.
    a=mask.astype('i4').cumsum(0).cumsum(1)
    hh,ww=144,240
    a=np.pad(a,((1,0),(1,0)))
    y,x=np.unravel_index(np.argmin(abs(a[hh:,ww:]-a[:-hh,ww:]-a[hh:,:-ww]+a[:-hh,:-ww]-hh*ww//2)),
                         (a.shape[0]-hh,a.shape[1]-ww))
    return [Image.fromarray(buf[y:y+hh,x:x+ww]).resize((ww*2,hh*2), Image.Resampling.NEAREST)
            for buf in [old,new]], [int(x),int(y),ww,hh]


def sheet(rows):
    font='/System/Library/Fonts/Hiragino Sans GB.ttc'
    title=ImageFont.truetype(font,22); sub=ImageFont.truetype(font,17)
    im=Image.new('RGB',(1016,86+345*len(rows)),(245,245,244))
    d=ImageDraw.Draw(im)
    d.text((20,12),'回放同帧对照    /    只改显示，原始像素不变',font=title,fill='#202426')
    for j,text in enumerate(['13b   旧回放','候选   保持 RGB 比例的高光过渡']):
        d.text((20+j*496,55),text,font=sub,fill='#264240')
    for i,(label,pair) in enumerate(rows):
        y=85+i*345
        for j,img in enumerate(pair):
            im.paste(img,(20+j*496,y))
        d.text((20,y+298),label,font=sub,fill='#344446')
    im.save(OUT/'playback.png')


def assess(path,legacy,new,vis):
    a,rgb,_=read(path)
    with path.open('rb') as f:
        header=f.read(65536)
    p=np.array(struct.unpack_from('>12f',header,header.index(b'prrf')+24),'<f4')
    name=path.parent.name if path.name=='first.mov' else path.stem
    check(a.shape==(H,W),'test frame geometry')
    before=h(a)
    old=legacy(a,p)
    out=new(a,p)
    check(h(a)==before,'input was modified')
    phases=phase_order(a)
    mn=phases[...,0]
    expect=shoulder(rgb,phases)
    err=abs(encode(expect).astype('i2')-out)
    check(err.max()<=1 and (err>0).mean()<.0001,'floating reference mismatch')
    peak=rgb.max(-1)
    check(np.array_equal(old[peak<K-1.e-5],out[peak<K-1.e-5]),'low tone changed')
    margin=a.reshape(H//4,4,W//4,4).max(axis=(1,3))<.98*65279+256
    mask=(old.min(-1)==255)&margin
    post=(out.min(-1)==255)&margin
    result={'gain':float(p[-1]),'linear_reference_max_error_code':int(err.max()),
            'code_mismatch_pct':percent(err>0),
            'pixels_over_knee_pct':percent(peak>K),
            'with_margin_old_white_pct':percent(mask),
            'with_margin_new_white_pct':percent(post),
            'old_white_after':dispersion(out,mask),
            'raw_sha256':before}
    clipped=(mn>=65408)&(peak>1.)
    result['all_phases_near_ceiling_pct']=percent(clipped)
    if clipped.any():
        result['ceiling_rgb_old']=np.median(old[clipped],axis=0).tolist()
        result['ceiling_rgb_after']=np.median(out[clipped],axis=0).tolist()
        check(np.all(out[clipped]==255),'complete saturation cast')
    if name=='m6400':
        # This particular shot is a pale wall with WB clipping on the green
        # channels first. Do not use this scene mask as a general test of colour.
        part=(phases[...,3]>=64512)&(mn<64512)
        def stats(v):
            return np.percentile(np.ptp(v[part],axis=-1),[50,95,99]).tolist()
        after=stats(out)
        result['partial_clip_pct']=percent(part)
        result['partial_rgb_range_p50_p95_p99']={
            'old':stats(old),'unprotected':stats(encode(shoulder(rgb))),'candidate':after}
        check(percent(part)>25 and after[0]<=6 and after[1]<=18 and after[2]<=26,
              'pink halo on clipped M6400 white object')
    if name in ('a400','a400_plus2','m6400','X2V_PRR_20261213_074736'):
        result.update(benchmark(a,p,legacy,new))
    if name in ('a400_plus2','X2V_PRR_20261213_074736') and mask.any():
        pair,crop=best_patch(old,out,mask)
        result['crop']=crop
        lo,hi=result['old_white_after']['luma_p5_p95']
        prefix='A 档  ISO 400，+2 EV' if name=='a400_plus2' else '实拍  12 月 13 日 07:47:36'
        vis.append((f'{prefix}    ·    有余量却回放纯白 {percent(mask):.2f}% → {percent(post):.2f}%    ·    原白区亮度 P5–P95：{lo:.0f}–{hi:.0f}',pair))
    return result


def main():
    src=OUT/'player/src'
    if (src/'prr_view.c').read_text()!=modified() or h((src/'display_shoulder.h').read_bytes())!=h((HERE/'display_shoulder.h').read_bytes()):
        raise RuntimeError('build candidate first')
    legacy=compile_player('base',PLAYER/'src')
    new=compile_player('proposed',src)
    scalar=compile_player('generic',src,True)
    info={'synthetic':quickcheck(legacy,new,scalar),'frames':{},'method':'raw decoded using archived FFmpeg; stock matrix/EV & C renderer; excludes display DPC, file I/O, hardware decoder and LCD'}
    info['lights']=colour_lights(legacy,new,scalar)
    vis=[]
    files=sorted((BASE/'video-tools-20261110/exposure').glob('*/first.mov'))+sorted(PRIV.glob('*.mov'))
    if not files:
        raise ValueError('missing source files')
    for path in files:
        name=path.parent.name if path.name=='first.mov' else path.stem
        res=assess(path,legacy,new,vis)
        info['frames'][name]=res
        print(name, res['with_margin_old_white_pct'], res['with_margin_new_white_pct'],
              res.get('host_median_ms'),res['old_white_after'], flush=True)
    if vis:
        sheet(vis)
    (OUT/'playback.json').write_text(json.dumps(info,indent=2)+'\n')


if __name__=='__main__':
    main()
