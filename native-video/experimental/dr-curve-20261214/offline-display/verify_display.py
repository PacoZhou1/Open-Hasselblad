"""Offline validation of the exact DCTL math. No source media or app writes.

Writes ONLY local-verification/dr-curve-20261214/offline-display.
Native host compilation checks the same DCTL body (not a replacement Python curve).
Metal compilation checks its device-language math; neither is a Resolve UI test.
"""
import ctypes
import hashlib
import json
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT / 'local-verification/dr-curve-20261214/offline-display'
sys.path.insert(0, str(HERE.parent.parent / 'high-iso-20261213'))
from display_audit import read, encode, BASE, PRIV

DCTL = HERE / 'X2V_Linear709_Shoulder.dctl'
SDK = Path('/Library/Application Support/Blackmagic Design/DaVinci Resolve/Developer/DaVinciCTL/README.txt')


def digest_file(p):
    digest=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(1024*1024),b''):
            digest.update(chunk)
    return digest.hexdigest()


def digest_array(a):
    return hashlib.sha256(a.tobytes()).hexdigest()


def build():
    code = DCTL.read_text()
    preamble = '''
#include <math.h>
#include <stddef.h>
typedef struct { float x,y,z; } float3;
static float3 make_float3(float r,float g,float b) { return (float3){r,g,b}; }
#define __DEVICE__
#define _fmaxf fmaxf
#define DEFINE_UI_PARAMS(name,label,type,value,...) static float name=value;
'''
    tail = '''
void draw(const float *src, float *out, size_t n, int on, float k) {
    enabled=on; knee=k;
    for(size_t i=0;i<n;i++) {
        float3 v=transform((int)n,1,(int)i,0,src[3*i],src[3*i+1],src[3*i+2]);
        out[3*i]=v.x; out[3*i+1]=v.y; out[3*i+2]=v.z;
    }
}
'''
    source = OUT / 'dctl-host.c'
    binary = OUT / 'dctl-host.dylib'
    source.write_text(preamble + code + tail)
    subprocess.run(['cc','-std=c11','-O2','-dynamiclib',str(source),'-o',str(binary)],check=True)
    fn = ctypes.CDLL(str(binary)).draw
    fn.argtypes = [ctypes.c_void_p,ctypes.c_void_p,ctypes.c_size_t,ctypes.c_int,ctypes.c_float]
    fn.restype = None

    def apply(a, on=True, k=.625):
        a = np.ascontiguousarray(a, dtype=np.float32)
        out = np.empty_like(a)
        fn(a.ctypes.data,out.ctypes.data,a.size//3,int(on),float(k))
        return out

    # Compile a real Metal entry point that invokes the unedited DCTL transform.
    metal = OUT / 'dctl-device.metal'
    metal.write_text('''#include <metal_stdlib>
using namespace metal;
#define __DEVICE__ inline
#define make_float3 float3
#define _fmaxf fmax
#define DEFINE_UI_PARAMS(name,label,type,value,...) constant float name=value;
''' + code + '''
kernel void verify_display(device const float *src [[buffer(0)]],
                           device float *dst [[buffer(1)]],
                           uint i [[thread_position_in_grid]]) {
    float3 v=transform(1,1,0,0,src[3*i],src[3*i+1],src[3*i+2]);
    dst[3*i]=v.x; dst[3*i+1]=v.y; dst[3*i+2]=v.z;
}
''')
    result = subprocess.run(['xcrun','-sdk','macosx','metal','-c',str(metal),'-o',str(OUT/'dctl-device.air')],
                            capture_output=True,text=True)
    (OUT/'metal-build.txt').write_text(result.stdout+result.stderr)
    assert result.returncode == 0, result.stderr
    return apply


def ratio_error(a,b):
    x=a.max(-1,keepdims=True)
    y=b.max(-1,keepdims=True)
    valid=(x[...,0]>1e-8)&(y[...,0]>1e-8)
    return float(np.max(abs(a[valid]/x[valid]-b[valid]/y[valid])))


def synthetic(apply):
    rng=np.random.default_rng(1214)
    samples=np.concatenate([rng.uniform(-.1,64,(100000,3)),
                            np.array([[0,0,0],[.18]*3,[.625]*3,[-.2]*3,
                                      [4,.1,.05],[.1,.05,4],[4,4,.1]],dtype='f4')]).astype('f4')
    tests=[]
    for k in [.25,.625,.9]:
        a=samples.copy(); b=apply(a,k=k)
        assert np.array_equal(a,samples)
        assert np.array_equal(apply(a,on=False,k=k),a)
        low=a.max(-1)<=np.float32(k)
        assert np.array_equal(a[low],b[low])
        assert np.isfinite(b).all() and b.max()<=1.000001
        err=ratio_error(a,b)
        assert err<3e-7
        ramp=np.geomspace(1e-7,64,100000).astype('f4')
        neutral=np.repeat(ramp[:,None],3,axis=1)
        v=apply(neutral,k=k)
        assert np.all(np.diff(v[:,0])>=0)
        assert np.array_equal(v[:,0],v[:,1]) and np.array_equal(v[:,0],v[:,2])
        edge=np.array([[k-1e-4]*3,[k]*3,[k+1e-4]*3],dtype='f4')
        sides=apply(edge,k=k)[:,0]
        slope=np.diff(sides)/np.diff(edge[:,0])
        assert np.max(abs(slope-1))<.003
        grey=apply(np.array([[.18]*3],dtype='f4'),k=k)
        assert np.array_equal(grey,np.array([[.18]*3],dtype='f4'))
        tests.append(dict(knee=k,bit_exact_bypass=True,bit_exact_below_knee=True,
                          middle_grey_linear=grey[0].tolist(),
                          linear_rgb_ratio_max_error=err,join_slopes=slope.tolist(),
                          neutral_monotone=True))
    values=np.array([0,.18,.625,1,2,4,8,16,64],dtype='f4')
    mapped=apply(np.repeat(values[:,None],3,axis=1))[:,0]
    return dict(random_pixels=len(samples),knees=tests,
                neutral_input_output=list(zip(values.tolist(),mapped.tolist())))


def frame(apply,path):
    media_sha=digest_file(path)
    raw,lin,gain=read(path)
    lin=np.ascontiguousarray(lin,dtype='f4')
    raw_hash=digest_array(raw); lin_hash=digest_array(lin)
    out=apply(lin); old=encode(lin); new=encode(out)
    assert np.array_equal(apply(lin,on=False),lin)
    low=lin.max(-1)<=.625
    assert np.array_equal(lin[low],out[low])
    assert np.array_equal(old[low],new[low])
    # The same conservative archived-player criterion: every site has >2% headroom.
    h,w=raw.shape
    clear=raw.reshape(h//4,4,w//4,4).max(axis=(1,3)) < .98*65279+256
    mask=(old.min(-1)==255)&clear
    err=ratio_error(lin,out)
    assert err<3e-7 and np.isfinite(out).all()
    assert raw_hash==digest_array(raw) and lin_hash==digest_array(lin)
    assert media_sha==digest_file(path)
    def pct(m): return round(float(m.mean())*100,5)
    report=dict(source=str(path.relative_to(ROOT)),source_sha256=media_sha,
                decoded_bayer_sha256=raw_hash,linear_rgb_sha256=lin_hash,
                geometry_linear=list(lin.shape),decode_gain=float(gain),
                immutable_source_verified=True,bypass_bit_exact=True,
                below_knee_bit_exact=True,linear_rgb_ratio_max_error=err,
                display_white_with_raw_margin_before_pct=pct(mask),
                display_white_with_raw_margin_after_pct=pct((new.min(-1)==255)&clear),
                all_phases_near_top_pct=pct((raw.reshape(h//4,4,w//4,4).min(axis=(1,3))>=65408)),
                negative_channel_pixels_pct=pct(lin.min(-1)<0),
                original_white_after_rgb_p5_p95=np.percentile(new[mask],[5,95],axis=0).tolist() if mask.any() else None)
    return report,old,new


def sheet(apply,rows):
    font='/System/Library/Fonts/Hiragino Sans GB.ttc'
    title=ImageFont.truetype(font,24); sub=ImageFont.truetype(font,17)
    im=Image.new('RGB',(1120,120+len(rows)*450+260),'#f3f4f2')
    d=ImageDraw.Draw(im)
    d.text((20,15),'成片显示变换  /  同帧离线解码 · 中灰不变 · 原始文件不变',font=title,fill='#19362f')
    d.text((20,57),'左：关闭    右：启用 .625 高光柔化    /    线性 RGB → DCTL 数学 → 相同 sRGB 编码',font=sub,fill='#354f46')
    y=95
    for name,before,after in rows:
        for j,a in enumerate([before,after]):
            im.paste(Image.fromarray(a).resize((528,396),Image.Resampling.LANCZOS),(20+552*j,y))
        d.text((20,y+405),name,font=sub,fill='#233e35')
        y+=450
    ramp=np.geomspace(.001,16,1056).astype('f4')
    rays=np.array([[1,1,1],[1,.08,.03],[.02,.10,1],[1,1,.03]],dtype='f4')
    for i,ray in enumerate(rays):
        a=ramp[None,:,None]*ray[None,None,:]
        for j,v in enumerate([a,apply(a)]):
            pic=np.repeat(encode(v),22,axis=0)
            im.paste(Image.fromarray(pic).resize((528,22)),(20+552*j,y+30*i))
    d.text((20,y+130),'合成渐变：中性、红、蓝、黄；亮部颜色比例保持，不做已饱和区域去色。',font=sub,fill='#233e35')
    d.text((20,y+160),'ISO6400 偏色保留用于暴露源饱和问题；这不是机内回放候选的高光重建。',font=sub,fill='#7a493c')
    im.save(OUT/'display-comparison.png')


def inventory():
    # Recompute the two existing XDR packets rather than trusting dated JSON notes.
    sys.path.insert(0,str(HERE.parent))
    from inspect_recording import inspect
    records=[]
    for relative in ['local-verification/full50-20261214/darkc24/sample.xdr',
                     'local-verification/full50-20261214/darkc24base/sample.xdr']:
        file=ROOT/relative
        result=inspect(file.read_bytes())
        x=result['xdr1']; row=x['rows'][0]; phases=list(result['source_phases'].values())
        records.append(dict(file=relative,sha256=result['file_sha256'],mode=x['readout'],fps=x['fps'],
                            iso=row['iso'],analog=row['analog'],digital=row['digital'],
                            shutter_us=row['tv']*1e6,samples=len(x['rows']),
                            optical_black=result['optical_black_mean'],
                            temporal_sigma_u16=[min(v['temporal'] for v in phases),max(v['temporal'] for v in phases)],
                            passes_dark_checks=all(not v['if_used_as_dark'] for v in phases),
                            physical_exposure_frame_match_proven=x['physical_exposure_frame_match_proven'],
                            native_white=x['native_white'],measured_scene_DR_EV=None))
    return records


def main():
    OUT.mkdir(parents=True,exist_ok=True)
    apply=build()
    tests=synthetic(apply)
    files=[(PRIV/'X2V_PRR_20261213_074736.mov','12 月 13 日 07:47:36 实拍'),
           (BASE/'video-tools-20261110/exposure/a400_plus2/first.mov','A 档 ISO400 +2 EV'),
           (BASE/'video-tools-20261110/exposure/m6400/first.mov','M 档 ISO6400：源饱和偏色未被掩盖')]
    frames=[]; rows=[]
    for path,name in files:
        report,before,after=frame(apply,path)
        frames.append(report); rows.append((name,before,after))
        print(name,report['display_white_with_raw_margin_before_pct'],'->',
              report['display_white_with_raw_margin_after_pct'],flush=True)
    sheet(apply,rows)
    info=dict(scope='Offline float scene-linear Rec.709 display transform; no sensor-DR claim.',
              input='Float linear Rec.709/D65 RGB after WB, gain, matrix; middle grey 0.18.',
              output='Linear Rec.709; no baked gamma or source writes.',
              compiled_exact_dctl_host=True,compiled_exact_math_metal=True,
              resolve_ui_loaded=False,resolve_render_verified=False,
              source_matrix_is_archived_metadata_not_new_color_calibration=True,
              dctl_sha256=digest_file(DCTL),local_dctl_sdk=str(SDK),
              local_dctl_sdk_sha256=digest_file(SDK),synthetic=tests,frames=frames,
              existing_xdr_recomputed=inventory(),measured_scene_DR_EV=None)
    (OUT/'verification.json').write_text(json.dumps(info,indent=2,ensure_ascii=False,allow_nan=False)+'\n')
    print(OUT/'verification.json')


if __name__=='__main__':
    main()
