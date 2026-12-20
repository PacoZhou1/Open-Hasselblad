"""Local 3-point reference fixture only. No camera or original-file writes."""
from pathlib import Path
import ctypes as C
import hashlib, json, os, sys, tempfile
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
LOCAL=ROOT/'local-verification'
OUT=LOCAL/'recovery-20261216/audit-play/hdr-output'
OUT.mkdir(exist_ok=True,parents=True)
os.environ['TMPDIR']=str(OUT)
os.environ['CLANG_MODULE_CACHE_PATH']=str(OUT/'modules')
SRC=LOCAL/'recovery-20261216/player-detail/src'
sys.path.insert(0,str(HERE.parents[1]/'audit-hdr'))
from pause_check import Renderer,frames,compact,W,H
import photo_bridge as pb

def take(name):
    src=LOCAL/'remaining-20261214'/name
    inputs=[next(src.glob('*.part'))]+[src/k for k in ('clip','size','tail','meta.json')]
    hashes=[pb.sha(f) for f in inputs]
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        tmp=Path(d)
        for f in inputs:(tmp/f.name).write_bytes(f.read_bytes())
        with compact(tmp,12) as (mov,n):
            assert n==12
            yield from frames(mov,[i if i in (0,5,11) else None for i in range(n)])
    assert hashes==[pb.sha(f) for f in inputs]

def repaired(renderer,raw):
    r=raw.copy()
    fn=renderer.lib.repaired
    fn.argtypes=[C.c_void_p,C.c_void_p,C.c_size_t]
    fn.restype=C.c_int
    n=fn(r.ctypes.data,renderer.sites.ctypes.data,renderer.sites.size)
    assert n>=0
    return r,n

def reference(renderer,raw,p):
    sdr,repairs=renderer.draw(raw,p,4)
    corrected,n=repaired(renderer,raw)
    assert repairs==n
    p3,r709,q=pb.scene_values(corrected,p)
    guarded,fade=pb.guard(p3,r709,q)
    base,gain,over=pb.encode(guarded)
    return dict(sdr=sdr,base=np.rint(base*255).astype('u1'),gain=np.rint(gain*255).astype('u1'),
                guarded=guarded,over=over,r709=r709,p3=p3,fade=fade,corrected=corrected,n=n)

def fixture():
    dst=OUT/'reference-roomnew';dst.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        r=Renderer(Path(tmp),src=SRC)
        for serial,(i,raw,p) in enumerate(take('roomnew'),1):
            a=reference(r,raw,p)
            info=dict(schema=1,serial=serial,frameIndex=i,width=W//4,height=H//4,baseGamma=2.2,
                      gainmapGamma=1,minimumGainmapValue=0,maximumGainmapValue=4,
                      epsilonBase=0,epsilonTarget=0,capacityMin=0,capacityMax=4,repairs=a['n'])
            for key in ('base','gain','sdr'):
                info[key]=f'{key}-{serial}.ppm'
                (dst/info[key]).write_bytes(b'P6\n972 728\n255\n'+a[key].tobytes())
            packet=json.dumps(info,separators=(',',':'))+'\n'
            (dst/f'ready-{serial}.json').write_text(packet)
            (dst/'ready.tmp').write_text(packet)
            (dst/'ready.tmp').replace(dst/'ready.json')
            print(serial,i,a['n'],flush=True)

if __name__=='__main__':fixture()
