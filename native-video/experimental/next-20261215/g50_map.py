"""Test whether a prior per-body map predicts anomalies in recorded 50p.
No coordinate export or writes to the source. Validate identity in the same
C loader used on the daily branch before reading a single candidate site."""
from pathlib import Path
import sys,json,ctypes as c,tempfile,subprocess
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'high-iso-20261213'))
import dark_holdout as dh
OUT=dh.BASE/'next-20261215/g50'
ARCHIVE=dh.BASE/'full50-20261214/ticketics'
PRIVATE=dh.BASE/'remaining-20261214/private/supplement.bin'
FIR=HERE.parent/'highiso-strong-20261214'
def load_map():
    old=np.array(json.loads((dh.PRIV/'col-projected.json').read_text())[0],dtype='<u4')
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'read.c').write_text('#include "body_map.h"\nint read_map(uint32_t *a,size_t *n,const char *p){return x2v_local_load(a,n,p);}\n')
        subprocess.run(['clang','-O2','-std=c11','-Wall','-Werror','-Wextra','-dynamiclib','-I',FIR,
            '-I',dh.OEM,p/'read.c','-o',p/'read.dylib'],check=True)
        fn=c.CDLL(str(p/'read.dylib')).read_map
        fn.argtypes=[c.c_void_p,c.POINTER(c.c_size_t),c.c_char_p]
        size=c.c_size_t(len(old))
        arr=np.zeros(len(old)+128,dtype='<u4')
        arr[:len(old)]=old
        arr[0]^=1
        assert fn(arr.ctypes.data,c.byref(size),bytes(PRIVATE))==-1 and size.value==len(old)
        arr[0]^=1
        assert fn(arr.ctypes.data,c.byref(size),bytes(PRIVATE))==42
    full=arr[:size.value].copy()
    assert len(full)==5133 and np.all(full[1:]>full[:-1]) and np.isin(old,full).all()
    extras=np.setdiff1d(full,old)
    assert len(extras)==42
    return full,extras
def gap(a,y,x):
    mid=a[y,x].astype('i4')
    hi=np.maximum.reduce([a[y+j,x+i] for j in (-2,0,2)for i in (-2,0,2) if j or i])
    return mid-hi

def run():
    full,extra=load_map()
    y,x=np.divmod(extra.astype('i4'),3888)
    assert (y%2==x%2).all()
    offsets=[(j,i) for j in range(-6,7,2)for i in range(-6,7,2)]
    assert min(y.min(),x.min(),dh.H-1-y.max(),dh.W-1-x.max())>8
    ny,nx=np.array([y+j for j,i in offsets]),np.array([x+i for j,i in offsets])
    count=offsets.index((0,0))
    f=ARCHIVE/Path((ARCHIVE/'clip').read_text().strip()).name
    ex=dh.tail(ARCHIVE/'tail')
    assert ex['nativeVideoISO']=='2510' and f.stat().st_size==3129307899
    measure=[]
    for i,raw in enumerate(dh.frames(f,548)):
        measure.append(gap(raw,ny,nx))
        if i%125==0:print(i,flush=True)
    assert len(measure)==546
    v=np.array(measure)
    halves=np.stack([np.median(z,axis=0) for z in np.split(v,3)])
    across=halves.min(0)
    record=dict(frames_skipped=2,frames=len(measure),iso=2510,base=5091,extra=42,
        scope='Prior 50p MOV after codec and OEM compensation; three consecutive blocks; 48 same-colour offset controls. No coordinate data.',
        strata=len(halves),levels={})
    for k in [512,1024,1400,2048]:
        score=(across>k).sum(1)
        record['levels'][k]=dict(sites=int(score[count]),best_shifted_control=int(np.delete(score,count).max()),
            thresholds_per_third=[int((a[count]>k).sum()) for a in halves])
    print(record)
    (OUT/'map.json').write_text(json.dumps(record,indent=2)+'\n')
if __name__=='__main__':run()
