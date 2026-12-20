"""Bench only, G50 colour-channel comparators; no installation.
Noise residual here uses decoded, compressed data, NOT the camera input.
"""
from bench import fn
from make_colour import *
from pathlib import Path
sys.path.insert(0,str(F.parent/'quality-20261214'))
from crossrate import dh
T=B/'g50triplet'
METRICS=B/'g50triplet'/'study'

def setup():
    METRICS.mkdir(exist_ok=True)
    assert (T/'nr_rows.h').read_bytes()==(DEST/'nr_rows.h').read_bytes()
    h=(DEST/'noise.h').read_text().split('/* Five samples')[0]
    assert 'x2v_nr_curve(' in h and 'x2v_nr_mix(' not in h
    assert (T/'noise.h').read_text()==h+(HERE/'triple.inc').read_text()
    # Compile directly against the same NEON filter. Here the loader is
    # after linearisation. Adjust threshold scale; do not reapply the row,
    # black level, WB, colour matrix, optical calibration or compression.
    source=r'''
// Resolve only against the selected variant, never the wrapper directory.
#include <nr_rows.h>
void run(const uint16_t *raw,uint16_t *dst,unsigned iso) {
    const float black=4056.6566467f;
    struct x2v_nr q=x2v_nr_curve(iso,black);
    float k=65279.f/(64681.f-black);
    q.base=(unsigned)(q.base*k+.5f); q.limit=(unsigned)(q.limit*k+.5f);q.black=256;
    for(int y=0;y<2912;y++){
        const uint16_t *s=raw+3888*y;
        uint16_t *d=dst+3888*y;
        int plane=y&1;
        for(int x=16;x<3872;x+=16){
            uint16x8x2_t a=vld2q_u16(s+x-16),b=vld2q_u16(s+x),c=vld2q_u16(s+x+16);
            b.val[plane]=x2v_nr_mix(a.val[plane],b.val[plane],c.val[plane],q);
            vst2q_u16(d+x,b);
        }
    }
}
'''
    # The clip is dark, far below the 7328-code cut-off in both domains.
    (METRICS/'after.c').write_text(source)
    funcs=[]
    for key,f in [('rb5',DEST),('rb3',T)]:
        so=METRICS/(key+'.dylib')
        subprocess.run(['clang','-Wall','-Werror','-O3','-std=c11','-dynamiclib','-I',f,
            '-I',SNAP/'prores-raw-encoder','-I',FUS,METRICS/'after.c','-o',so],check=True)
        fun=ct.CDLL(str(so)).run
        fun.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_uint];fun.restype=None
        funcs.append(fun)
    # Only the far (+/-4) taps see this impulse. An accidental common
    # include path or loader alias must fail before computing any result.
    flat=np.full((2912,3888),1000,'u2')
    flat[100,96]=flat[100,104]=1080
    probe=[]
    for f in funcs:
        result=flat.copy()
        f(flat.ctypes.data,result.ctypes.data,2510)
        probe.append(int(result[100,100]))
    assert probe==[1020,1000],probe
    print('Kernel discriminator:',probe,flush=True)
    return funcs

def dark(funcs):
    d=OUT/'ticketics'
    path=d/Path((d/'clip').read_text().strip()).name
    info=dh.tail(d/'tail')
    iso=int(info['nativeVideoISO'])
    assert path.stat().st_size==3129307899 and iso==2510
    data=[];different=0
    for frame in dh.frames(path,14):
        raw=frame.copy()
        samples=[raw]
        for f in funcs:
            b=raw.copy()
            f(raw.ctypes.data,b.ctypes.data,iso)
            assert np.array_equal(b[0::2,1::2],raw[0::2,1::2])
            assert np.array_equal(b[1::2,0::2],raw[1::2,0::2])
            samples.append(b)
        different+=int(np.count_nonzero(samples[1]!=samples[2]))
        data.append(np.stack([[b[120+q:2750:8,152+r:3752:8] for q,r in [(0,0),(0,1),(1,0),(1,1)]]
                              for b in samples]))
    v=np.diff(np.asarray(data,'f4'),axis=0)
    v-=np.median(v,axis=(3,4),keepdims=True)
    trim=np.percentile(abs(v),99.9,axis=(3,4),keepdims=True)
    levels=np.median(np.sqrt(np.minimum(v*v,trim*trim).mean((3,4))/2.),axis=0)
    assert different>0 and len(data)==12
    return dict(sample=str(path.name),iso=iso,frames=12,changed_between_variants=different,labels=['off','rb5','rb3'],
     order='R,G1,G2,B',sigma=levels.round(2).tolist(),
     reduction_percent=((1.-levels/levels[0])*100).round(2).tolist(),green_identical=True)

def time_comparison():
    funcs=[fn(n,f) for n,f in [('pair5',DEST),('pair3',T)]]
    src=np.random.default_rng(402).integers(3800,4800,(2946,3968),dtype=np.uint16)
    src &= 0xfff0
    dest=np.empty((2912,3968),'u2')
    def step(i):
        start=time.perf_counter_ns()
        funcs[i](src.ctypes.data,dest.ctypes.data,2510)
        return (time.perf_counter_ns()-start)/1e6
    for i in [0,1]*3:step(i)
    pairs=np.zeros((40,2))
    for j in range(len(pairs)):
        for i in [j%2,1-j%2]: pairs[j,i]=step(i)
    ratio=pairs[:,1]/pairs[:,0]
    return dict(host_only=True,labels=['rb5','rb3'],n=len(pairs),
        median_ms=np.median(pairs,0).round(4).tolist(),paired_ratio_p25_p50_p75=np.percentile(ratio,[25,50,75]).round(4).tolist())
if __name__=='__main__':
    functions=setup()
    output={'time':time_comparison(),'offline_dark_replay':dark(functions)}
    (T/'comparison.json').write_text(json.dumps(output,indent=2)+'\n')
    print(output)
