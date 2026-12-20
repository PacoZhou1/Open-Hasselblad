"""Compile the transfer pair, then feed scene-linear values from recorded Bayer frames.
No DCTL auto-install or camera operations. Supplemental gain signal stays in memory."""
from pathlib import Path
import sys,struct,subprocess,json,tempfile,ctypes as ct
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'dr-curve-20261214/offline-display'))
from compare_room import linear,metadata,compact,ROOM,DEC,H,W,ROOT,digest_file
E=ROOT/'local-verification/recovery-20261216'
def compile_curve(t,k):
    name=['X2V_Linear_to_LogC4_Curve','X2V_LogC4_Curve_to_Linear'][k]
    body=(HERE/'post'/(name+'.dctl')).read_text()
    f=t/(name+'.c')
    f.write_text('''#include <math.h>
typedef struct {float x,y,z;}float3;
static float3 make_float3(float r,float g,float b){return (float3){r,g,b};}
#define __DEVICE__ static inline
#define _exp2f exp2f
#define _log2f log2f
'''+body+'''
void run(float* p,float* d,int n){
  for(int i=0;i<n;i+=3){
    float3 v=transform(1,1,0,0,p[i],p[i+1],p[i+2]);
    d[i]=v.x;d[i+1]=v.y;d[i+2]=v.z;
  }
}
''')
    lib=t/(name+'.dylib')
    subprocess.run(['clang','-O3','-std=c11','-dynamiclib',f,'-o',lib],check=True)
    metal=t/(name+'.metal')
    metal.write_text('''#include <metal_stdlib>
using namespace metal;
#define __DEVICE__ inline
#define make_float3 float3
#define _log2f log2
#define _exp2f exp2
'''+body+'''
kernel void test_curve(device const packed_float3 *p [[buffer(0)]], device packed_float3 *d [[buffer(1)]],
                       uint i [[thread_position_in_grid]]){
  d[i]=transform(1,1,0,0,p[i].x,p[i].y,p[i].z);
}
''')
    fn=ct.CDLL(str(lib)).run
    fn.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int];fn.restype=None
    def apply(x):
        assert x.size%3==0
        x=np.ascontiguousarray(x,dtype='f4')
        y=np.empty_like(x)
        fn(x.ctypes.data,y.ctypes.data,x.size)
        assert np.isfinite(y).all()
        return y
    return apply

def roundtrip(im,enc,dec):
    log=enc(im);back=dec(log)
    err=float((abs(im-back)/np.maximum(abs(im),1.)).max())
    assert err<3e-6,err
    return err
def gain_check(lin,raw):
    # Isolate transport quantisation from tone mapping and gamut. No
    # assertion that the OEM window accepts this format or luminance.
    x=np.maximum(lin,0)
    peak=x.max(-1)
    g=np.maximum(peak,1.)
    base=x/g[...,None]
    hdrStops=np.clip(np.log2(g),0,4)
    map8=np.rint(hdrStops*255./4.)
    base10=np.rint(np.where(base<.0031308,12.92*base,1.055*base**(1/2.4)-.055)*1023)/1023
    rec=np.where(base10<.04045,base10/12.92,((base10+.055)/1.055)**2.4)
    decoded=rec*np.exp2(map8*(4./255.))[...,None]
    safe=raw.reshape(H//4,4,W//4,4).max(axis=(1,3))<.98*65279+256
    valid=safe & (peak>1.) & (peak<=16.)
    err=(abs(decoded-x).max(-1)/np.maximum(peak,1.))[valid]
    return {'above_SDR_with_source_room_pct':round(100*float(valid.mean()),4),
            'p99_contribution_error_pct':round(100*float(np.percentile(err,99)),4)if err.size else None,
            'outside_test_domain_pct':round(100*float((peak>16).mean()),4)}

def run():
    out={'scope':'Host linear RGB + DCTL math compiled C/Metal. No extra sensor stops or actual HDR panel output measured.','takes':{}}
    with tempfile.TemporaryDirectory()as tmp:
        path=Path(tmp)
        enc,dec=[compile_curve(path,k) for k in range(2)]
        ramp=np.linspace(-.024,470,65538,dtype='f4')
        assert (np.diff(enc(ramp))>0).all()
        out['ramp_error']=roundtrip(ramp,enc,dec)
        ramp.tofile(path/'ramp.f32')
        shaders=[next(path.glob('X2V_'+stem+'*.metal')) for stem in ('Linear','LogC4')]
        subprocess.run(['xcrun','swift',HERE/'curve_test.swift',*shaders,path/'ramp.f32',path/'gpu.f32'],check=True)
        encoded,back=np.fromfile(path/'gpu.f32','f4').reshape(2,-1)
        err=float(np.max(abs(back-ramp)/np.maximum(abs(ramp),1)))
        diff=float(np.max(abs(encoded-enc(ramp))))
        out['gpu_roundtrip']=err;out['gpu_vs_cpu']=diff
        assert err<4e-6 and diff<1e-6,(err,diff)
        out['grey']=enc(np.array([0,.18,1.])).tolist()
        print('linear 0, 0.18, 1',out['grey'],flush=True)
        for name in ('roomref','roomnew','roomfir'):
            base=ROOM/name
            dest=path/name;dest.mkdir()
            part=next(base.glob('*.part'))
            digest=digest_file(part)
            for k in ('clip','tail','meta.json','size',part.name):(dest/k).symlink_to(base/k)
            tail=(dest/'tail').read_bytes();pos=tail.index(b'co64')+12
            frames=[]
            with compact(dest,12) as (movie,n):
                assert n==12
                cmd=[DEC,'-v','error','-xerror','-threads','4','-i',movie,'-frames:v','12','-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1']
                with subprocess.Popen(cmd,stdout=subprocess.PIPE)as proc:
                    for k in range(n):
                        data=proc.stdout.read(W*H*2);assert len(data)==W*H*2
                        if k not in (0,5,11):continue
                        raw=np.frombuffer(data,dtype='<u2').reshape(H,W)
                        rgb=linear(raw,metadata(part,struct.unpack_from('>Q',tail,pos+k*8)[0]))
                        frames.append(dict(i=k,curve_error=roundtrip(rgb,enc,dec),**gain_check(rgb,raw)))
                    assert proc.wait(timeout=5)==0
            assert digest==digest_file(part)
            out['takes'][name]=frames
            print(name,frames[0],flush=True)
    (E/'scene.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
