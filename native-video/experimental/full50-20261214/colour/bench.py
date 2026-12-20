"""Algorithm comparison on local ARM64. Not an in-camera throughput number."""
from make_colour import *
def fn(tag,headers):
    d=DEST/'tests'
    lib=d/(tag+'.dylib')
    subprocess.run(['clang','-O3','-std=c11','-Wall','-Werror','-dynamiclib','-I',headers,
        '-I',SNAP/'prores-raw-encoder','-I',FUS,F/'nr_bench.c','-o',lib],check=True)
    mod=ct.CDLL(str(lib)).run
    mod.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_uint]
    mod.restype=None
    return mod
def timed():
    labels=['prior','strength','rb']
    funcs=[fn(tag,path) for tag,path in zip(labels,[BASE,FIR,DEST])]
    rng=np.random.default_rng(1011)
    src=rng.integers(0,65536,(2946,3968),np.uint16)
    src[:1500]=np.clip(rng.normal(4350,150,(1500,3968)),0,65535).astype(np.uint16)&0xfff0
    targets=[np.zeros((2912,3968),np.uint16) for _ in funcs]
    def step(i,iso):
        start=time.perf_counter_ns()
        funcs[i](src.ctypes.data,targets[i].ctypes.data,iso)
        return (time.perf_counter_ns()-start)/1e6
    y,x=np.ogrid[:2912,:3968]
    select=((x^y)&1)==0
    select&=(x>=16)&(x<3872)
    for iso in (800,1600,2510,5000,6400,12672,51200):
        step(1,iso)
        step(2,iso)
        assert np.array_equal(targets[1][select],targets[2][select])
    for _ in range(4):
        for i in range(3):step(i,6400)
    t=np.zeros((36,3))
    for r in range(t.shape[0]):
        for i in [r%3,(r+1)%3,(r+2)%3]:t[r,i]=step(i,6400)
    report=dict(host_only=True,labels=labels,iso=6400,n=len(t),median_ms=np.round(np.median(t,axis=0),4).tolist(),
      rb_vs_prior=round(float(np.median(t[:,2]/t[:,0])),4),rb_vs_full=round(float(np.median(t[:,2]/t[:,1])),4),
      p95_ms=np.round(np.percentile(t,95,axis=0),4).tolist())
    (DEST/'bench.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report)
if __name__=='__main__':timed()
