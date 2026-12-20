"""Replay the incremental mapped-site gate only; no clip is modified or written."""
from residuals import *
import tempfile,ctypes as ct
DAY=WORK.parent/'daily/progressive'
TRIAL=dh.BASE/'remaining-20261214/trial-j'
FIR=HERE.parent/'highiso-strong-20261214'
from g50_map import PRIVATE
def bind(td,oem):
    t=Path(td)
    header=(DAY/'24/raster_plan.h').read_text()
    (t/'raster_plan.h').write_text(header)
    (t/'progressive.h').write_bytes((HERE/'oem_shadow.h').read_bytes())
    (t/'test.c').write_text('''
#include "body_map.h"
#include "shadow.h"
static unsigned shadow_frame_iso;
#define X2V_TRIAL_SHADOW 1
#include "raster_plan.h"
int init(uint32_t *p,size_t *n,const char *f){return shadow_load(p,n,f);}
int test(const uint16_t *a,const uint32_t *sites,size_t n,unsigned iso,int32_t *delta){
    struct x2v_dpc_patch plan[X2V_DPC_MAX_SITES];
    shadow_frame_iso=iso;
    if(source_plan(a,3888,3888*2912,sites,n,plan))return -1;
    for(unsigned i=0;i<n;i++)delta[i]=plan[i].armed?(int)plan[i].value-a[sites[i]]:0;
    return 0;
}
''')
    lib=t/'gate.dylib'
    subprocess.run(['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-dynamiclib',
        '-I',t,'-I',DAY/'24','-I',FIR,'-I',dh.OEM,t/'test.c','-o',lib],check=True)
    fn=ct.CDLL(str(lib))
    fn.init.argtypes=[ct.c_void_p,ct.POINTER(ct.c_size_t),ct.c_char_p]
    full=np.zeros(5300,dtype='<u4');full[:len(oem)]=oem
    n=ct.c_size_t(len(oem))
    assert fn.init(full.ctypes.data,ct.byref(n),bytes(PRIVATE))==42
    fn.test.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_size_t,ct.c_uint,ct.c_void_p]
    def run(plane,sites,iso):
        assert plane.shape==(2912,3888) and plane.flags['C_CONTIGUOUS'] and plane.dtype==np.uint16
        assert sites.dtype==np.uint32 and sites.flags['C_CONTIGUOUS'] and len(sites)<=5091
        delta=np.zeros(len(sites),np.int32)
        assert fn.test(plane.ctypes.data,sites.ctypes.data,len(sites),iso,delta.ctypes.data)==0
        assert np.max(delta)<=0
        return delta
    return run
def history(clip,count):
    with compact(clip,count)as (path,n):
        assert n==count
        frames=list(dh.frames(path,count))
        assert len(frames)==count-2
        return np.stack(frames)
def evaluate(raw,iso,run,sites):
    y,x=np.divmod(sites.astype(np.int32),3888)
    diff=gap(raw,y,x)
    delta=np.stack([run(a,sites,iso) for a in raw])
    base=np.stack([run(a,sites,0) for a in raw])
    assert np.array_equal(base[base!=0],delta[base!=0])
    if iso<=3200:assert np.array_equal(base,delta)
    common=diff+base
    proposed=diff+delta
    def facts(d):
        return {'fixed':{str(k):int(np.sum((d>k).sum(0)*4>=3*len(d))) for k in [512,1024,1536]},
            'hits_gt512':int((d>512).sum()),'flicker_p99':float(np.percentile(np.abs(np.diff(d,axis=0)),99))}
    return {'n':len(raw),'iso':iso,'sites':len(sites),'before':facts(common),'after':facts(proposed),
            'candidate_only':int((delta!=base).sum())}
def main():
    sites,extra=load_map()
    oem=np.setdiff1d(sites,extra)
    y,x=np.divmod(oem.astype('i4'),3888)
    keep=(y>=20)&(y<2892)&(x>=20)&(x<3868)
    candidates=oem[keep]
    controls=[]
    for step in (-12,12):
        moved=(candidates.astype(np.int32)+step*3888+step).astype(np.uint32)
        controls.append(np.setdiff1d(moved,sites))
    report={'scope':'Counterfactual after ProRes RAW decode. No preview, encoder feedback, neighbour updates or device.',
            'criteria':'Over 512/1024/1536 above max of 8 same-phase independent neighbours on >=75% frames. No coordinates in results.',
            'takes':{}}
    with tempfile.TemporaryDirectory()as t:
        run=bind(t,oem)
        def record(key,raw,iso):
            res=evaluate(raw,iso,run,candidates)
            res['controls']=[evaluate(raw,iso,run,test)for test in controls]
            print(key,'ISO',iso,res['before']['fixed'],res['after']['fixed'],'changes',res['candidate_only'],[n['candidate_only'] for n in res['controls']],flush=True)
            report['takes'][key]=res
        for mode in ('24','25','30'):
            for tag in ('z7','z8'):
                folder=WORK/tag/mode
                record(tag+mode,decode(folder),int(dh.tail(folder/'tail')['nativeVideoISO']))
            old=TRIAL/('j'+mode+'map')
            record('dark'+mode,history(old,12),int(dh.tail(old/'tail')['nativeVideoISO']))
        for take in ['g3afplain','g3mf2','g3stretch']:
            folder=TRIAL/take
            with compact(folder,13) as (file,n):
                assert n==13
                u=np.stack(list(dh.frames(file,n)))
            record(take,u,int(dh.tail(folder/'tail')['nativeVideoISO']))
            record(take+'-forced',u,12672)
    (WORK/'oem-replay.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
