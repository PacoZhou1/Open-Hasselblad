"""Offline six-shot assembly. Accepts original uncompressed 3FRs only.
Writes a labelled, uncalibrated 16-bit DNG for inspection, never a camera 3FR.
"""
from pathlib import Path
import argparse,contextlib,ctypes as c,json,os,shutil,subprocess,sys,tempfile,time,stat
import numpy as np
import tifffile as tf
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SIX=HERE.parent/'pixel-shift-20261215'
OUT=ROOT/'local-verification/next-20261215/auto6'
sys.path.insert(0,str(SIX))
import preflight as pf

class Layout(c.Structure):
    _fields_=[('fd',c.c_int*7),('offset',c.c_uint64*7),
              ('w',c.c_uint),('h',c.c_uint),('stride',c.c_uint),
              ('dx',c.c_int),('phase',c.c_uint8*4)]
def build(directory):
    exe=directory/'auto6.dylib'
    subprocess.run(['cc','-std=c11','-Wall','-Wextra','-Werror','-O3',
        '-I',SIX,'-dynamiclib',HERE/'rows_file.c',SIX/'auto6.c','-o',exe],check=True)
    lib=c.CDLL(str(exe))
    lib.x2v_auto6_fd.argtypes=[c.POINTER(Layout)]
    lib.x2v_auto6_fd.restype=c.c_int
    return lib

def reject(ok,msg):
    if not ok:raise ValueError(msg)
def fingerprint(f):
    st=os.fstat(f.fileno())
    return st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns
def same_file(f):
    t=os.lstat(f.name)
    return stat.S_ISREG(t.st_mode) and (t.st_dev,t.st_ino)==fingerprint(f)[:2]
def frame(f):
    with tf.TiffFile(f) as t:
        main=t.pages[0]
        reject(t.byteorder=='<' and not t.is_bigtiff and main.tags[272].value=='X2D II 100C','not the expected 3FR')
        pages=list(t.pages)
        raw,=[x for x in pages+[z for y in pages if y.pages for z in y.pages] if int(x.photometric)==32803]
        reject(raw.shape==(8842,11904) and raw.bitspersample==16 and raw.samplesperpixel==1
               and int(raw.compression)==1 and not raw.is_tiled and raw.dtype==np.dtype('uint16'),'unsupported RAW storage')
        off,=raw.dataoffsets
        size,=raw.databytecounts
        reject(size==8842*11904*2 and off+size<=fingerprint(f)[2] and off%2==0,'truncated or misaligned data')
        x,y=raw.tags[50719].value
        w,h=raw.tags[50720].value
        reject((x,y,w,h)==(128,96,11656,8742),'unexpected crop')
        if 33422 in raw.tags:
            reject(bytes(raw.tags[33422].value)==bytes([0,1,1,2]),'unsupported CFA')
        exif=main.tags[34665].value
        capture=tuple(exif[k] for k in ('ExposureTime','FNumber','ISOSpeedRatings','FocalLength'))
        black=raw.tags[50714].value
        white=raw.tags[50717].value
        reject(black==(4096,1) and 61440<=white<=65535,'unknown black/white scale')
        orient=int(main.tags[274].value)
        mat=tuple(main.tags[50721].value)
        neutral=tuple(main.tags[50728].value)
        reject(len(mat)==18 and len(neutral)==6 and all(x>0 for x in mat[1::2]+neutral),'invalid colour metadata')
        lighting=int(main.tags[50778].value) if 50778 in main.tags else 0
        return off+2*(y*11904+x),dict(width=w,height=h,stride=11904,black=black,white=white,
             matrix=mat,neutral=neutral,orientation=orient,capture=capture,illuminant=lighting)

def dng_header(path,spec,simulated):
    w,h=2*spec['width']-2,2*spec['height']-2
    # Green/Red on the first output row and Blue/Green on the next.
    label='X2V Auto6 '+('SYNTHETIC' if simulated else '3FR MERGE UNCALIBRATED')
    tags=[(271,'s',0,'X2V',False),(272,'s',0,label,False),
        (274,'H',1,spec['orientation'],False),(33421,'H',2,(2,2),False),
        (33422,'B',4,(1,0,2,1),False),(50706,'B',4,(1,4,0,0),False),
        (50707,'B',4,(1,1,0,0),False),(50708,'s',0,label,False),
        (50710,'B',3,(0,1,2),False),(50711,'H',1,1,False),
        (50713,'H',2,(1,1),False),(50714,'2I',1,spec['black'],False),
        (50717,'I',1,spec['white'],False),(50719,'I',2,(0,0),False),
        (50720,'I',2,(w,h),False),(50721,'2i',9,spec['matrix'],False),
        (50728,'2I',3,spec['neutral'],False),(50778,'H',1,spec['illuminant'],False),
        (50829,'I',4,(0,0,h,w),False)]
    return tf.imwrite(path,data=None,shape=(h,w),dtype='<u2',byteorder='<',photometric=32803,
        rowsperstrip=h,metadata=None,software='X2V offline Auto6',description=label,
        extratags=tags,returnoffset=True)
def brightness(planes,black,white,xy):
    # Scan the entire common field except a border, not just textured tiles.
    # The 16x16 integration suppresses phase and linear shot noise.
    import cv2
    def reduced(a):
        h,w=np.asarray(a.shape)//16
        b=np.zeros((h,w,4),np.float32)
        for k in range(4):
            b[:,:,k]=cv2.resize(a[k//2:h*16:2,k%2:w*16:2],(int(w),int(h)),interpolation=cv2.INTER_AREA)
        return b-black
    grid=reduced(planes[0])
    kernel=np.ones((3,3),np.uint8)
    hi=cv2.dilate(grid,kernel)
    lo=cv2.erode(grid,kernel)
    ceiling=hi+1536+.2*np.maximum(hi,0)
    floor=lo-1536-.2*np.maximum(lo,0)
    ref=cv2.GaussianBlur(grid,(5,5),.9)
    mask=(ref>480)&(ref<(white-black)*.90)
    stats=[]
    for p,(x,y) in zip(planes[1:],xy[1:]):
        z=reduced(p)
        fail=((z>ceiling)|(z<floor))[1:-1,1:-1]
        reject(not np.any(fail[:-1,:-1]&fail[:-1,1:]&fail[1:,:-1]&fail[1:,1:]),
               'motion or local colour change')
        z=cv2.GaussianBlur(z,(5,5),.9)
        affine=np.float32([[1,0,x/16],[0,1,y/16]])
        z=cv2.warpAffine(z,affine,(z.shape[1],z.shape[0]),
                       flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP,borderMode=cv2.BORDER_REFLECT)
        deltas=[]
        for k in range(4):
            valid=mask[:,:,k]
            reject(valid.sum()>=max(32,.005*valid.size),'not enough exposure evidence')
            q=float(np.median(z[:,:,k][valid]/ref[:,:,k][valid]))
            reject(.975<=q<=1.025,'exposure or colour mismatch')
            deltas.append(round(q,5))
        d=np.abs(z-ref)
        changed=(d>160+.12*np.maximum(ref,0)).sum(axis=2)>=2
        local=cv2.boxFilter(changed.astype(np.float32),-1,(7,7))[2:-2,2:-2]
        reject(local.size and local.max()<.45,'motion or local illumination change')
        stats.append(dict(ratios=deltas,peak_changed_fraction=round(float(local.max()),5)))
    return stats

def validate(raws,spec):
    verdict=pf.check(([pf.planes(x) for x in batch] for batch in zip(*(pf.patches(a) for a in raws))))
    reject(verdict['eligible'],verdict.get('reason','invalid geometry'))
    verdict['exposure']=brightness(raws,spec['black'][0],spec['white'],verdict['xy'])
    return verdict

def stream(lib,files,starts,output,offset,spec,dx):
    req=Layout((c.c_int*7)(*[f.fileno() for f in files],output.fileno()),
        (c.c_uint64*7)(*starts,offset),spec['width'],spec['height'],spec['stride'],dx,
        (c.c_uint8*4)(0,1,3,2))
    rc=lib.x2v_auto6_fd(c.byref(req))
    if rc:raise OSError(f'six-shot stream failed: {rc}')

def check_file(path,spec):
    shape=tuple(2*spec[k]-2 for k in ['height','width'])
    with tf.TiffFile(path) as t:
        g=t.pages[0]
        reject(g.shape==shape and int(g.photometric)==32803 and g.bitspersample==16
               and g.tags[33422].value==bytes([1,0,2,1])
               and g.tags[50714].value==spec['black'] and g.tags[50717].value==spec['white']
               and len(g.dataoffsets)==1 and g.databytecounts==(2*shape[0]*shape[1],)
               and g.dataoffsets[0]+g.databytecounts[0]<=path.stat().st_size,'damaged DNG')
def assemble(files,offsets,spec,target,simulated=False,lib=None,valid=None):
    reject(target.suffix.lower()=='.dng' and not target.exists(),'new .dng output required')
    reject(len(files)==len(offsets)==6,'need six frames')
    info=[fingerprint(f) for f in files]
    reject(all(same_file(f) for f in files),'expected independent regular files')
    reject(len({v[:2] for v in info})==6,'same source file used twice')
    w,h=spec['width'],spec['height']
    target.parent.mkdir(exist_ok=True,parents=True)
    need=8*(w-1)*(h-1)
    reject(shutil.disk_usage(target.parent).free>need+64*1024**2,'not enough free space')
    t=time.monotonic()
    total=(h-1)*spec['stride']+w
    inputs=[np.ndarray((h,w),'<u2',buffer=np.memmap(f,'<u2',mode='r',offset=o,shape=(total,)),
             strides=(2*spec['stride'],2)) for f,o in zip(files,offsets)]
    verdict=validate(inputs,spec)
    del inputs
    prepared=time.monotonic()
    with tempfile.TemporaryDirectory(prefix='.x2v-six-',dir=target.parent) as work:
        d=Path(work)
        partial=d/'work.tif'
        offset,n=dng_header(partial,spec,simulated)
        reject(n==need,'pixel range')
        if lib is None:lib=build(d)
        start=time.monotonic()
        with partial.open('r+b',buffering=0) as output:
            stream(lib,files,offsets,output,offset,spec,verdict['dx'])
            os.fsync(output.fileno())
        check_file(partial,spec)
        reject([fingerprint(f)for f in files]==info and all(same_file(f)for f in files),
               'input modified during assembly')
        reject(valid is None or valid(),'capture group changed before publication')
        os.link(partial,target)
    return dict(width=2*w-2,height=2*h-2,simulated=simulated,bytes=target.stat().st_size,
                check_s=round(prepared-t,3),stream_sync_s=round(time.monotonic()-start,3),checks=verdict)
def sources(files,target):
    reject(len(files)==6,'six distinct 3FR photos in capture order required')
    with contextlib.ExitStack() as stack:
        return from_open([stack.enter_context(reader(p)) for p in files],target)
def reader(p):
    return open(p,'rb',opener=lambda p,f:os.open(p,f|os.O_NOFOLLOW|os.O_NONBLOCK))
def from_open(streams,target,valid=None):
    inspected=[frame(f) for f in streams]
    a=inspected[0][1]
    for _,s in inspected[1:]:
        reject(all(s[k]==a[k] for k in a if k not in ('neutral','white')),'exposure, lens or geometry changed')
        # White balance metadata can drift even on a stable scene.
        # Preserve frame 0 as-shot; do not bake six WB transforms into the mosaic.
    whites=[s['white'] for _,s in inspected]
    reject(max(whites)-min(whites)<=256,'incompatible white levels')
    return assemble(streams,[t[0] for t in inspected],dict(a,white=min(whites)),target,valid=valid)
if __name__=='__main__':
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument('inputs',type=Path,nargs=6)
    cli.add_argument('-o','--output',type=Path,required=True)
    args=cli.parse_args()
    print(json.dumps(sources(args.inputs,args.output),indent=2))
