"""Controlled comparison on the very same output sites. No saved pictures."""
import ctypes as ct
import subprocess,tempfile,json
from pathlib import Path
import cv2
import numpy as np
HERE=Path(__file__).resolve().parent
EDGE=192
M=16
K=2*EDGE+2*M
PARITY=((0,1),(1,2))
def fn(tmp):
    lib=tmp/'merge.dylib'
    subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O3','-shared','-fPIC',
        HERE/'auto6.c',HERE/'sample_bridge.c','-o',lib],check=True,cwd=tmp)
    call=ct.CDLL(str(lib)).merge_test
    six=np.ctypeslib.ndpointer(dtype=np.uint16,ndim=3,flags='C_CONTIGUOUS')
    result=np.ctypeslib.ndpointer(dtype=np.uint16,ndim=2,flags='C_CONTIGUOUS')
    call.argtypes=[six,result,ct.c_uint,ct.c_uint,ct.c_int,ct.c_int]
    call.restype=ct.c_int
    return call

def sample(grid,x,y):
    return cv2.remap(grid,x.astype('f'),y.astype('f'),cv2.INTER_CUBIC,
                     borderMode=cv2.BORDER_REFLECT_101)
def sources():
    y,x=np.mgrid[:K,:K].astype('f')
    for deg in (0,30,45,90):
        d=np.deg2rad(deg)
        coord=x*np.cos(d)+y*np.sin(d)
        for freq in (.13,.33,.62):
            # cycles per original photosite; grid itself is twice as dense
            wave=11000*np.sin(np.pi*freq*coord+.22)
            yield ('neutral',f'{deg}/{freq}',np.stack([wave+27800]*3,axis=2))
            yield ('colour',f'{deg}/{freq}',np.stack([wave+27800,27800-.3*wave,27800-wave],axis=2))
    # The two old, unrelated pictures supply textures, not physical Auto6
    # shots. Treat four coarsened planes as a continuous test field only.
    from audit import RAW
    from preflight import open_raw
    for p in sorted(RAW.glob('still-reference-*/B*.3FR')):
        data=open_raw(p)
        for r,c in ((.25,.24),(.25,.67),(.5,.51),(.72,.65),(.76,.27)):
            y,x=int(data.shape[0]*r)//2*2,int(data.shape[1]*c)//2*2
            a=data[y:y+2*K,x:x+2*K].astype('f')
            green=(a[::2,1::2]+a[1::2,::2])*.5
            grid=np.stack([a[::2,::2],green,a[1::2,1::2]],axis=2)
            yield ('texture',f'{p.stem}/{r}/{c}',cv2.GaussianBlur(grid,(0,0),.80))
def simulate(grid,dx,jitter):
    y,x=np.mgrid[:EDGE,:EDGE].astype('f')
    channels=np.array(PARITY)[y.astype(int)%2,x.astype(int)%2]
    poses=np.array([(0.,0.),(0,-1),(dx,0),(dx,-1),(dx*.5,-.5),(dx*.5,-1.5)])
    # Sweep nonzero residuals of equal length with different directions.
    dirs=np.deg2rad([0,30,135,260,65,345])
    poses[1:]+=jitter*np.stack([np.cos(dirs[1:]),np.sin(dirs[1:])],axis=1)
    yy,xx=np.mgrid[:EDGE,:EDGE]
    def frame(a,b):
        return sample(grid,M+2*(x-a),M+2*(y-b))[yy,xx,channels]
    return np.clip(np.rint(np.stack([frame(a,b) for a,b in poses])),0,65535).astype(np.uint16)

def reconstruct(call,grid,dx,offset):
    src=simulate(grid,dx,offset)
    w=2*EDGE-2
    merged=np.empty((w,w),dtype=np.uint16)
    assert call(src,merged,EDGE,EDGE,dx,0)==0
    bounded=np.empty_like(merged)
    assert call(src,bounded,EDGE,EDGE,dx,1)==0
    y,x=np.mgrid[:w,:w]
    colors=np.array([[1,0],[2,1]])[y%2,x%2]
    sx=x+2*int(dx<0)
    sy=y+2
    truth=grid[M+sy,M+sx,colors]
    # Single: reconstruct each co-sited parity independently by cubic
    # interpolation. Four: first interleave full RGB at integer locations,
    # interpolate the missing half positions using the same cubic method.
    single=np.zeros_like(truth,dtype=np.float32)
    four=np.zeros_like(single)
    for iy in range(2):
        for ix in range(2):
            c=PARITY[iy][ix]
            mask=colors==c
            weight=.5 if c==1 else 1
            data=src[0,iy::2,ix::2].astype('f')
            single[mask]+=weight*sample(data,(sx-ix*2)/4,(sy-iy*2)/4)[mask]
            iy0,ix0=np.mgrid[1:EDGE,int(dx<0):EDGE-1+int(dx<0)]
            my=(iy0-iy)%2
            mx=(ix0-ix)%2
            data=src[(2*mx+my),iy0-my,ix0+dx*mx].astype('f')
            four[mask]+=weight*sample(data,x*.5,y*.5)[mask]
    hybrid=np.where(colors==1,merged,four).clip(0,65535).round()
    assert np.array_equal(bounded[colors==1],merged[colors==1])
    def err(z):
        e=(z-truth)[12:-12,12:-12]
        planes=colors[12:-12,12:-12]
        rms=lambda x:float(np.sqrt(np.mean(x.astype(np.float64)**2)))
        return [rms(e),rms(e[planes==1]),rms(e[planes!=1])]
    return np.array([err(z) for z in (single,four,merged,hybrid,bounded)])

def run():
    trials={}
    with tempfile.TemporaryDirectory() as t:
        call=fn(Path(t))
        for domain,label,grid in sources():
            for shift in (0,.15,.3):
                a=np.array([reconstruct(call,grid,dx,shift) for dx in (-1,1)])
                if shift==0:
                    assert a[:,2,1].max()<=.51
                trials.setdefault((domain,shift),[]).extend(a)
    out={'scope':'synthetic translations and coarsened texture; not actual motion or sensor resolution',
         'columns':['all','green','red_and_blue'],'rows':['one_cubic','four_cubic','six_stream','six_green_four_rb','bounded_stream'],
         'unit':'median of per-test RMSE at identical GRBG sites in 16 bit code values',
         'groups':{}}
    for (domain,shift),points in trials.items():
        a=np.array(points)
        k=f'{domain}/{shift}'
        out['groups'][k]=dict(cases=len(a),median=np.median(a,axis=0).round(3).tolist(),
          lower_than_four=(a[:,2]<a[:,1]).sum(axis=0).tolist(),
          bounded_vs_six=(a[:,4]<a[:,2]).sum(axis=0).tolist(),
          mixed_vs_six=(a[:,3]<a[:,2]).sum(axis=0).tolist())
        print(k,np.median(a[:,:,0],axis=0).round(2),out['groups'][k]['bounded_vs_six'][0])
    (HERE/'comparison.json').write_text(json.dumps(out,indent=2)+'\n')
if __name__=='__main__':run()
