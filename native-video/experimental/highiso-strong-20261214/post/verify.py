"""Cross-compile unedited DCTL body with test wrappers. No Resolve installation or editing."""
from pathlib import Path
import subprocess, sys, ctypes as ct, json,hashlib
import numpy as np,cv2
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from spatial import OUT,REGIONS,metrics,luminance
WORK=OUT/'post'
DCTL=HERE/'X2V_Chroma_SDR.dctl'

def compile_():
    WORK.mkdir(exist_ok=True)
    h=DCTL.read_text()
    host=WORK/'probe.c'
    host.write_text('''#include <math.h>
typedef struct {float x,y,z;} float3;
#define make_float3(r,g,b) ((float3){r,g,b})
#define __TEXTURE__ const float *
#define __DEVICE__ static inline
#define _fminf fminf
#define _tex2D(t,x,y) ((t)[(y)*p_Width+(x)])
#define DEFINE_UI_PARAMS(name,label,type,value,...) static float name=value;
''' + h + '''
void apply(float *a,float *b,int w,int h,float mix,float gate){
    x2vMix=mix; x2vGate=gate;
    for(int y=0;y<h;y++)for(int x=0;x<w;x++){
        float3 c=transform(w,h,x,y,a,a+w*h,a+2*w*h);
        int i=3*(y*w+x);b[i]=c.x;b[i+1]=c.y;b[i+2]=c.z;
    }
}
''')
    target=WORK/'probe.dylib'
    subprocess.run(['cc','-std=c11','-Wall','-Werror','-O3','-dynamiclib',host,'-o',target],check=True)
    f=ct.CDLL(str(target)).apply
    f.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_int,ct.c_int,ct.c_float,ct.c_float];f.restype=None
    metal=WORK/'probe.metal'
    metal.write_text('''#include <metal_stdlib>
using namespace metal;
#define __DEVICE__ inline
#define __TEXTURE__ texture2d<float, access::read>
#define _tex2D(t,x,y) t.read(uint2(x,y)).r
#define _fminf fmin
#define make_float3 float3
#define DEFINE_UI_PARAMS(name,label,type,value,...) constant float name=value;
'''+h+'''
kernel void verify(texture2d<float,access::read> r [[texture(0)]],
                    texture2d<float,access::read> g [[texture(1)]],
                    texture2d<float,access::read> b [[texture(2)]],
                    texture2d<float,access::write> dst [[texture(3)]],
                    uint2 xy [[thread_position_in_grid]]) {
    if (xy.x>=dst.get_width() || xy.y>=dst.get_height())return;
    dst.write(float4(transform(dst.get_width(),dst.get_height(),xy.x,xy.y,r,g,b),1.0f),xy);
}
''')
    subprocess.run(['xcrun','-sdk','macosx','metal','-c',metal,'-o',WORK/'probe.air'],check=True)
    def apply(a,mix=.55,gate=.075):
        v=np.ascontiguousarray(a.transpose(2,0,1),'f4')
        b=np.empty(a.shape,'f4')
        f(v.ctypes.data,b.ctypes.data,a.shape[1],a.shape[0],mix,gate)
        return b
    return apply

def run():
    apply=compile_()
    rng=np.random.default_rng(1424)
    scene=rng.random((316,389,3),dtype=np.float32)
    edge=np.zeros((35,47,3),np.float32)
    edge[:,:23]=[1,0,0];edge[:,23:]=[0,.2126/.7152,0]
    assert np.array_equal(edge,apply(edge,1,.18))
    assert np.array_equal(scene,apply(scene,0))
    flat=np.clip(.12+.023*rng.standard_normal(scene.shape),0,1).astype('f4')
    neutral=np.repeat(scene[:,:,:1],3,axis=2)
    assert np.max(np.abs(neutral-apply(neutral)))<2e-7
    extra=scene.copy();extra[...,0]=1.2
    assert np.array_equal(extra,apply(extra))
    worst=0.
    for a in [scene,flat,scene[:1],scene[:,:1],scene[:1,:1]]:
        for strength,gate in [(1,.18),(.55,.075),(1,.015)]:
            out=apply(a,strength,gate)
            assert np.isfinite(out).all() and out.min()>=-1.e-6 and out.max()<=1.000001
            worst=max(worst,float(np.max(np.abs(luminance(a)-luminance(out)))))
    assert worst<3.e-7
    result=dict(dctl_sha=hashlib.sha256(DCTL.read_bytes()).hexdigest(),
        cpu_tests=True,metal_compiled=True,resolve_tested=False,encoded_luma_max_drift=worst,crops={})
    for tag in ('roomref','roomnew'):
        for i,label in enumerate(REGIONS):
            a=cv2.imread(str(OUT/(tag+'-p'+str(i)+'.png')))[:,:,::-1].astype('f4')/255.
            b=apply(a)
            # Compare floating-point output; quantize only the visual sample.
            m=[metrics(x[3:-3,3:-3]*255.) for x in (a,b)]
            result['crops'][tag+':'+label]=m
            print(tag,label,[(q['chroma_hf'],q['luma_hf']) for q in m])
            assert abs(m[0]['luma_hf']-m[1]['luma_hf'])<.002
            sample=np.rint(np.clip(b[:,:,::-1],0.,1.)*255.).astype('uint8')
            assert cv2.imwrite(str(WORK/(tag+'-p'+str(i)+'.png')),sample)
    (WORK/'verification.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n')
if __name__=='__main__':run()
