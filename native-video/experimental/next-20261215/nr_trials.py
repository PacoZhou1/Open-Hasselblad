"""Bench guarded RB changes using the actual G50 filters. No camera actions."""
from pathlib import Path
from measure_rows import D,OUT,HERE,ROOT,sha,FUS,SRC,src,oem,one
import numpy as np,ctypes as ct,os,subprocess,json,tempfile,time,shutil
import random

def changed(d,center=False,planar=False):
    h=(d/'nr_rows.h').read_text()
    if center:
        mid=(HERE/'centered.h').read_text()
        a=h.index('static inline uint16x8_t x2v_nr_lin')
        b=h.index('/* Only process',a)
        mid=mid[mid.index('static inline int mid_safe'):mid.index('static inline int mid_compatible')]
        h=h[:a]+mid+h[a:b].replace('x2v_nr_lin','nr_original')+h[b:]
        # Keep the unrestricted implementation available; use the
        # centered form only when both ends of the range fit.
        a=h.index('static inline void rb_store')
        b=h.index('static inline void x2v_nr_rows',a)
        r=h[a:b]
        h=h[:a]+r.replace('x2v_nr_lin','nr_original')+r.replace('rb_store','mid_store').replace('rb_line','mid_line_nr').replace('x2v_nr_lin','mid_lin')+h[b:]
        h=one(h,'        if(cls)rb_line(s,d,1,full,1,m,g,off);', '''        if(mid_safe((uint32_t)gain,vgetq_lane_u32(off,0))){
            uint32x4_t seed=vsubq_u32(vdupq_n_u32(3221225472u),off);
            if(cls)mid_line_nr(s,d,1,full,1,m,g,seed);
            else if(r&1)mid_line_nr(s,d,0,full,1,m,g,seed);
            else mid_line_nr(s,d,0,full,0,m,g,seed);
        }
        else if(cls)rb_line(s,d,1,full,1,m,g,off);''')
    if planar:
        h=one(h,'    uint16x8_t a=x2v_nr_load(s,cls,full),b=x2v_nr_load(s+8,cls,full);',
              '''    if(!cls)return vld2q_u16(s);
    if(full){
        uint16x8x2_t a=vld2q_u16(s-7936),b=vld2q_u16(s+7936);
        a.val[0]=vrhaddq_u16(a.val[0],b.val[0]);
        a.val[1]=vrhaddq_u16(a.val[1],b.val[1]);
        return a;
    }
    uint16x8_t a=x2v_nr_load(s,cls,full),b=x2v_nr_load(s+8,cls,full);''')
        h=h.replace('uint16x8x2_t pair=vzipq_u16(', 'uint16x8x2_t pair={{').replace(
             ',g,off));\n    vst1q_u16(d,pair.val[0]);vst1q_u16(d+8,pair.val[1]);',
             ',g,off)}};\n    vst2q_u16(d,pair);')
        assert 'vst2q_u16(d,pair)' in h
    return h

def flags(d):
    return ['clang','-std=c11','-Wall','-Wextra','-Werror','-O3','-I',d,'-I',D,'-I',src,'-I',FUS,'-I',oem,'-I',SRC]
def bench(t,holdout=False):
    source=t/'bench.c'
    source.write_text('''#include "nr_rows.h"
static struct x2v_hist_packet pkt;
void run(const uint16_t *raw,uint16_t *out,float b,unsigned iso,int hist){
    const struct prr_pre param={.g=PRR_PRE_GEOM_MODE21,.class_first=5,.white=64681.f};
    const struct x2v_nr m=x2v_nr_curve(iso,b);
    pkt.columns=122;pkt.cell_rows=91;
    for(int i=0;i<2912;i+=32)
        x2v_nr_rows(&param,raw,out,b,i,i+32,hist?&pkt:0,m,1);
}
''')
    libs=[];funcs={}
    for name,mid,planar in [('ref',False,False),('center',True,False),('lanes',False,True),('both',True,True)]:
        if holdout and name not in ('ref','both'):continue
        d=t/name
        d.mkdir()
        (d/'nr_rows.h').write_text(changed(D,mid,planar))
        path=d/'filter.dylib'
        subprocess.run([*flags(d),'-dynamiclib',source,'-o',path],check=True)
        libs.append(ct.CDLL(str(path)))
        fn=libs[-1].run
        pair=np.ctypeslib.ndpointer(dtype=np.uint16,ndim=2,flags='C_CONTIGUOUS')
        fn.argtypes=[pair,pair,ct.c_float,ct.c_uint,ct.c_int]
        fn.restype=None
        funcs[name]=fn
    rng=np.random.default_rng(49302 if holdout else 3181)
    order=random.Random(3218)
    dest=[np.full((2912,3968),4224,np.uint16) for _ in funcs]
    times={name:[]for name in funcs}
    for i in range(-8,160 if holdout else 96):
        if i%8==0:
            raw=rng.integers(3584,4656,size=(2946,3968),dtype=np.uint16)
            raw[:,1248:1776]=rng.integers(0,65536,size=(2946,528),dtype=np.uint16)
            raw[:,2200:3000]+=np.arange(800,dtype=np.uint16)*16
        keys=list(funcs)
        if holdout:
            if (i%2==0):keys.reverse()
        else:order.shuffle(keys)
        hist=i%3==0; black=(4055.123,4096.,4201.9,3999.99)[i%4]
        iso=(800,1600,2510,6400,204800)[i%5]
        if holdout: black=3977.203+(i//2%6)*15.05
        for k,key in enumerate(keys):
            start=time.perf_counter_ns()
            funcs[key](raw,dest[k],black,iso,int(hist))
            dt=(time.perf_counter_ns()-start)/1e6
            if i>=0:times[key].append(dt)
        assert all(np.array_equal(v,dest[0])for v in dest[1:])
    out={}
    for name in funcs:
        ratio=np.array(times[name])/times['ref']
        out[name]=dict(n=len(ratio),ms=round(float(np.median(times[name])),4),
            q=np.percentile(ratio,[25,50,75]).round(4).tolist(),faster=int((ratio<1).sum()),
            header=sha(t/name/'nr_rows.h'))
        if holdout:
            dist=np.random.default_rng(511).choice(ratio,(5000,len(ratio)),replace=True)
            out[name]['resampled_median_95pct']=np.quantile(np.median(dist,axis=1),[.025,.975]).round(4).tolist()
        print(name,out[name]['q'],flush=True)
    return out

def check(t,mode):
    data=t/mode
    logs=[]
    for sanitizer in ('address,undefined','thread'):
        cc=flags(data)+['-fsanitize='+sanitizer,'-fno-sanitize-recover=all']
        for kind in (['oracle','image'] if sanitizer!='thread' else ['image']):
            source=data/(kind+'.c')
            shutil.copyfile(D/'tests'/source.name,source)
            files=[source]
            if kind=='image':
                files+=['-DX2V_FUSED_50_NR=1',oem/'oem_spotmap.c',D.parent/'fir/host/reference.c']
            subprocess.run([*cc,*files,'-o',data/'test'],check=True)
            logs.append(subprocess.check_output([data/'test'],text=True,timeout=55).strip())
    return logs
def main():
    with tempfile.TemporaryDirectory()as td:
        t=Path(td);report=bench(t)
        best='both'  # pre-registered candidate; do not retune on the holdout
        print('checking',best,flush=True)
        report[best]['checks']=check(t,best)
        report['selected']=best
        OUT.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(t/best/'nr_rows.h',OUT/'selected_nr.h')
        (OUT/'high-speed.json').write_text(json.dumps(report,indent=2)+'\n')
        print(report[best],flush=True)
        with tempfile.TemporaryDirectory()as check_t:
            holdout=bench(Path(check_t),True)
        assert holdout[best]['header']==report[best]['header']
        (OUT/'holdout.json').write_text(json.dumps(holdout,indent=2)+'\n')
if __name__=='__main__':main()
