"""Generate physical-scale, synthetic CFA records and independently check a full DNG."""
import json,tempfile,contextlib,sys
from pathlib import Path
import cv2
import numpy as np
import tifffile as tf
import merge as m
OUT=m.OUT
def tile():
    # Band-limited detail and smooth brightness across a cyclic grid.
    y,x=np.mgrid[:2048,:2048].astype('float32')
    a=np.random.default_rng(38071).normal(size=x.shape).astype('float32')
    f=np.zeros_like(a)
    for std,scale in ((.95,2300),(2,4300),(8,10500),(24,4600)):
        tmp=cv2.GaussianBlur(np.pad(a,128,'wrap'),(0,0),std)[128:-128,128:-128]
        f+=scale*tmp/tmp.std()
    phase=np.float32(2*np.pi/2048)
    f=27500+f*.50+7400*np.sin(x*phase*37+y*phase*23)
    f+=1600*np.cos((x*278+y*309)*phase)
    channels=[f+2000*np.sin(x*phase*7),f,f-1500*np.cos(y*phase*4)]
    return np.stack([np.rint(v.clip(4500,64000)).astype('<u2') for v in channels],-1)

def sample(src,frame,dx):
    a,b=((0,0),(0,-2),(2*dx,0),(2*dx,-2),(dx,-1),(dx,-3))[frame]
    block=np.empty((1024,1024),'<u2')
    for y,x,k in ((0,0,0),(0,1,1),(1,0,1),(1,1,2)):
        yy=(np.arange(y,1024,2)*2-b)%2048
        xx=(np.arange(x,1024,2)*2-a)%2048
        block[y::2,x::2]=src[yy[:,None],xx,k]
    return block

def spec():
    return dict(width=11656,height=8742,stride=11904,orientation=1,black=(4096,1),white=64681,
            matrix=(32404,10000,-15371,10000,-4986,10000,-9693,10000,18760,10000,415,10000,
                    557,10000,-2040,10000,10570,10000),
            neutral=(1,1,1,1,1,1),illuminant=21)

def build_inputs(td,src,dx,head=2318592):
    s=spec()
    for i in range(6):
        path=td/f'frame-{i}.bin'
        block=np.tile(sample(src,i,dx),(1,12))[:,:s['stride']].copy()
        block[:,s['width']:]=0xabcd
        with path.open('xb') as f:
            f.seek(head)
            for y in range(0,s['height'],1024):
                f.write(memoryview(block[:min(1024,s['height']-y)]))
        yield path
def run():
    OUT.mkdir(exist_ok=True,parents=True)
    target=OUT/'X2V_SIMULATED_Auto6_407MP.dng'
    src=tile()
    with tempfile.TemporaryDirectory(dir=OUT) as tmp,contextlib.ExitStack() as stack:
        photos=list(build_inputs(Path(tmp),src,1))
        fs=[stack.enter_context(p.open('rb')) for p in photos]
        report=m.assemble(fs,[2318592]*6,spec(),target,True)
        print(report['checks']['xy'],report['stream_sync_s'],flush=True)
        (OUT/'result.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':run()
