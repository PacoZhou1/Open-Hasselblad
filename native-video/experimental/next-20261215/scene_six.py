"""Stress the native validator with non-periodic photographic texture.
No actuator or screen. Generated inputs are temporary. No 3FR photographs copied out."""
from simulate_six import *
from subprocess import run
def frames(original,d,dx,sigma=0,rng=2003):
    with original.open('rb') as f:
        header=f.read(32768)
    a=m.pf.open_raw(original)
    gen=np.random.default_rng(rng)
    h,w=a.shape
    def kernel(t):
        axis=np.arange(-5,6)
        weights=np.sinc(axis+t)*np.kaiser(11,6.5)
        return (weights/np.sum(weights)).astype('float32')
    order=((0,0),(0,-1),(dx,0),(dx,-1),(.5*dx,-.5),(.5*dx,-1.5))
    for i,(x,y) in enumerate(order):
        p=d/f'local-{i}.3fr'
        with p.open('xb') as fp:
            fp.write(header)
            fp.truncate(210510336+32768)
        z=np.memmap(p,dtype='<u2',mode='r+',offset=2318592,shape=(h,11904))
        for k in range(4):
            phase=a[k//2::2,k%2::2]
            b=cv2.sepFilter2D(phase,cv2.CV_32F,kernel(x*.5),kernel(y*.5))
            if sigma:b+=gen.standard_normal(b.shape,dtype=np.float32)*sigma
            z[k//2::2,k%2:w:2]=np.rint(b).clip(0,65535).astype('<u2')
        z.flush()
        del z
        yield p
def evaluate(paths):
    r=run([OUT/'auto6-host','--check','-',*paths],capture_output=True,text=True,timeout=40)
    return dict(rc=r.returncode,estimate=r.stdout.splitlines(),error=r.stderr.split(' (')[0])
if __name__=='__main__':
    for i,p in enumerate(sorted((m.ROOT/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))):
        with tempfile.TemporaryDirectory() as td:
            paths=list(frames(p,Path(td),(-1)**i))
            print(i,evaluate(paths),flush=True)
