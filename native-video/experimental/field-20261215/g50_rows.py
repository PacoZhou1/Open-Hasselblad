"""Offline only: compare encoding-surface write variants to the 5-tap G50 run."""
import json,ctypes as c,tempfile,sys,subprocess,random,time
from ui_stage import Path,HERE,WORK,ROOT
N=HERE.parent/'next-20261215'
sys.path.insert(0,str(N))
from measure_rows import OUT,FUS,SRC,src,oem,one,sha,check_source
import numpy as np
F=ROOT/'local-verification/remaining-20261214/g50colour'
ACTUAL=OUT/'quality5-progressive-map'
BASE=OUT/'candidates/combined'
DEST=WORK/'g50-offline'
Q=ACTUAL/'receipt.json'
def variation(kind):
    src0=(BASE/'nr_rows.h').read_text()
    assert sha(BASE/'nr_rows.h')==sha(OUT/'selected_nr.h')
    assert sha(F/'noise.h')==json.loads(Q.read_text())['mix']
    if kind=='stock':return src0
    h=src0
    args=kind.split('_')
    if 'plain' in args:
        # Unzip only the filtered phase, avoid decomposing the other input.
        h=h[:h.index('    if(!cls)return vld2q_u16(s);')]+h[h.index('    uint16x8_t a=x2v_nr_load(s,cls,full)'):]
    if 'zip' in args:
        h=h.replace('    vst2q_u16(d,pair);','''    uint16x8x2_t interleaved=vzipq_u16(pair.val[0],pair.val[1]);
    vst1q_u16_x2(d,interleaved);''')
    if 'wide' in args:
        h=h.replace('unroll_count(2)','unroll_count(4)')
    if 'pref' not in args:
        h=h.replace('if(!(x&31) &&','if(0 && !(x&31) &&')
    return h

def variants(t,kinds):
    srcfile=t/'run.c'
    srcfile.write_text('''#include "nr_rows.h"
static struct x2v_hist_packet hist;
void run(const uint16_t *raw,uint16_t *out,float b,unsigned iso,int histogram,int full,int white){
    const struct prr_pre param={.g=PRR_PRE_GEOM_MODE21,.class_first=5,.white=white};
    const struct x2v_nr m=x2v_nr_curve(iso,b);
    hist.columns=122;hist.cell_rows=91;
    for(int i=0;i<2912;i+=32){
        if(full)x2v_nr_rows(&param,raw,out,b,i,i+32,histogram?&hist:0,m,1);
        else x2v_nr_rows(&param,raw,out,b,i,i+32,histogram?&hist:0,m,0);
    }
}
''')
    funcs={}
    for k in kinds:
        folder=t/k;folder.mkdir()
        (folder/'nr_rows.h').write_text(variation(k))
        lib=folder/'run.dylib'
        subprocess.run(['clang','-std=c11','-O3','-Werror','-Wall','-Wextra','-dynamiclib','-I',folder,'-I',F,
            '-I',src,'-I',FUS,'-I',oem,'-I',SRC,srcfile,'-o',lib],check=True)
        fn=c.CDLL(str(lib)).run
        raster=np.ctypeslib.ndpointer(dtype=np.uint16,ndim=2,flags='C_CONTIGUOUS')
        fn.argtypes=[raster,raster,c.c_float,c.c_uint,c.c_int,c.c_int,c.c_int]
        fn.restype=None
        funcs[k]=fn
    return funcs
def compare(kinds,count=48,seed=5151):
    DEST.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory()as td:
        funcs=variants(Path(td),kinds)
        rng=np.random.default_rng(seed)
        order=random.Random(seed)
        times={k:[]for k in kinds}
        orig=np.full((2912,3968),4224,np.uint16)
        test=orig.copy()
        for i in range(-6,count):
            if i== -6 or i%8==0:
                raw=rng.integers(2900,6144,(2946,3968),dtype=np.uint16)
                raw[:,400:1400]=rng.integers(0,65536,(2946,1000),dtype=np.uint16)
                raw[:,2200:3800]+=np.arange(1600,dtype=np.uint16)*30
            blk=(4096.,4021.343,4011.75,4096.,8192.,1024.)[i%6]
            iso=(800,1600,4000,6400,12672,25600,409600)[i%7]
            ctl=(blk,iso,i%2,i!=-1,61440 if i< -2 else 64681)
            funcs['stock'](raw,orig,*ctl)
            trace=kinds.copy()
            order.shuffle(trace)
            for name in trace:
                st=time.perf_counter_ns()
                funcs[name](raw,test,*ctl)
                dur=time.perf_counter_ns()-st
                assert np.array_equal(orig,test),(name,i)
                if i>=0:times[name].append(dur)
    result={'scope':'CPU ordinary RAM, 5 tap single-thread, alternated, no camera device','frames':count,'cases':{}}
    for k in kinds:
        ratio=np.array(times[k])/times['stock']
        stat=dict(median_ms=round(np.median(times[k])/1e6,4),q=np.percentile(ratio,[25,50,75]).round(4).tolist(),
                  faster=int((ratio<1).sum()))
        result['cases'][k]=stat
        print(k,stat,flush=True)
    (DEST/f'candidates-{seed}.json').write_text(json.dumps(result,indent=2)+'\n')
if __name__=='__main__':
    compare(['stock','no','wide','wide_pref','plain','zip','zip_pref','plain_zip','plain_zip_wide','plain_zip_wide_pref'])
