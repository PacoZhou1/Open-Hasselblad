from pathlib import Path
import ctypes as ct
import subprocess as sp
import numpy as np
import sys, time, json
from build import FUS, SNAP, OUT, HERE

def link(tag):
    root=OUT/tag
    lib=root/'nr_host.dylib'
    sp.run(['clang','-O3','-std=c11','-Wall','-Werror','-dynamiclib','-I',SNAP/'prores-raw-encoder','-I',FUS,'-I',root,HERE/'nr_bench.c','-o',lib],check=True)
    f=ct.CDLL(str(lib)).run
    f.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_uint]
    f.restype=None
    return f

def run(repeats=15,variant='exact'):
    if repeats<3: raise ValueError('at least three pairs')
    if variant not in ('exact','exactrow'): raise ValueError(variant)
    name='ticketicsdepnrtailfaira55'
    runs=[link(name),link(name+variant)]
    rng=np.random.default_rng(611)
    src=rng.integers(0,65536,size=(2946,3968),dtype=np.uint16)
    src[:1488]=np.clip(rng.normal(4400,100,(1488,3968)),0,65535).astype(np.uint16)&0xfff0
    dst=[np.zeros((2912,3968),dtype=np.uint16) for _ in runs]
    def once(i,iso):
        args=(src.ctypes.data,dst[i].ctypes.data,iso)
        before=time.perf_counter_ns()
        runs[i](*args)
        return (time.perf_counter_ns()-before)*1e-6
    for iso in (800,1600,2510,3200,51200,409600,6400):
        for i in (0,1): once(i,iso)
        np.testing.assert_array_equal(*dst)
    samples=np.zeros((repeats,2))
    for j in range(repeats):
        for i in ((0,1) if j%2 else (1,0)):
            samples[j,i]=once(i,6400)
    result=dict(host_only=True,iso=6400,frames_per_variant=repeats,identical=True,
        median_ms=np.median(samples,axis=0).tolist(),
        median_paired_ratio=float(np.median(samples[:,1]/samples[:,0])),both_ms=samples.tolist())
    (OUT/(name+variant)/'host-bench.json').write_text(json.dumps(result,indent=2)+'\n')
    print({k:v for k,v in result.items() if k!='both_ms'})
if __name__=='__main__':run(int(sys.argv[1]) if len(sys.argv)>1 else 15,sys.argv[2] if len(sys.argv)>2 else 'exact')
