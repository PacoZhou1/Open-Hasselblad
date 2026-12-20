"""Export X2V RGGB samples to scene-linear P3-D65 OpenEXR for Resolve.
Default one frame; explicit frame count and fresh output name required for a sequence.
All intermediate data stays in this experiment's output directory.
"""
import argparse
from fractions import Fraction
import json
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path

import cv2
import numpy as np
from host import Host, HERE, OUT, DEC, SRC, W, H, movie_table, read_frames, sha

P3=(.68,.32,.265,.69,.15,.06,.3127,.3290)


def full(lib,raw,meta,guard):
    plane=raw.copy()
    n=lib.lib.repair_full(plane.ctypes.data,lib.sites.ctypes.data,lib.sites.size)
    if n<0:raise RuntimeError('DPC')
    rgb=cv2.demosaicing(plane,cv2.COLOR_BayerRGGB2RGB_EA)
    assert rgb.dtype==np.uint16 and rgb.shape==(H,W,3) and rgb.flags.c_contiguous
    linear=np.empty_like(rgb,dtype='f4')
    touched=lib.lib.linear_full(plane.ctypes.data,rgb.ctypes.data,meta.ctypes.data,linear.ctypes.data,guard)
    assert np.isfinite(linear).all()
    return linear,n,touched


def tag(blob,w,h,fps):
    """Add missing EXR chromaticities to a fresh FFmpeg ZIP16 scanline file.
    Relocate every chunk offset by the same metadata size. Reject other layouts.
    """
    assert blob[:8]==bytes.fromhex('762f310102000000')
    fields={}
    p=8
    while blob[p]:
        q=blob.index(b'\0',p)
        name=blob[p:q]
        p=blob.index(b'\0',q+1)+1
        n,=struct.unpack_from('<I',blob,p)
        fields[name]=blob[p+4:p+4+n]
        p+=4+n
    assert fields[b'compression']==bytes([3]) and fields[b'lineOrder']==bytes([0])
    assert fields[b'pixelAspectRatio']==struct.pack('<f',1.)
    assert fields[b'framesPerSecond']==struct.pack('<ii',fps.numerator,fps.denominator)
    assert fields[b'dataWindow']==fields[b'displayWindow']==struct.pack('<4i',0,0,w-1,h-1)
    if b'chromaticities' in fields:
        assert fields[b'chromaticities']==struct.pack('<8f',*P3)
        return blob
    item=b'chromaticities\0chromaticities\0'+struct.pack('<I8f',32,*P3)
    blocks=(h+15)//16
    offsets=struct.unpack_from(f'<{blocks}Q',blob,p+1)
    start=p+1+8*blocks
    end=start
    for j,offset in enumerate(offsets):
        assert offset==end
        y,n=struct.unpack_from('<II',blob,offset)
        assert y==j*16
        end+=8+n
    assert end==len(blob)
    updated=struct.pack(f'<{blocks}Q',*(offset+len(item) for offset in offsets))
    return blob[:p]+item+b'\0'+updated+blob[start:]


def write_frame(p,linear,fps):
    h,w,_=linear.shape
    data=np.ascontiguousarray(linear.transpose(2,0,1)[[1,2,0]],dtype='<f4').tobytes()
    cmd=['ffmpeg','-v','error','-nostdin','-f','rawvideo','-r',str(fps),'-s',f'{w}x{h}',
         '-pix_fmt','gbrpf32le','-i','pipe:0','-frames:v','1','-vf','setsar=1','-c:v','exr',
         '-compression','zip16','-format','float','-gamma','1','-f','image2pipe','pipe:1']
    blob=subprocess.check_output(cmd,input=data)
    with p.open('xb') as t:
        t.write(tag(blob,w,h,fps))
    after=subprocess.check_output(['ffmpeg','-v','error','-nostdin','-i',p,
                                   '-pix_fmt','gbrpf32le','-f','rawvideo','pipe:1'])
    if after!=data:raise RuntimeError('FP32 EXR readback mismatch')
    return dict(file=p.name,sha256=sha(p),bytes=p.stat().st_size,min=float(linear.min()),
                max=float(linear.max()),aboveOne=int((linear.max(-1)>1).sum()),
                negative=int((linear.min(-1)<0).sum()),bitExactRGB=True)


def export(movie,name,start=0,count=1,step=1,guard=True):
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,64}',name):raise ValueError('new output name required')
    if step not in (1,2,4) or guard not in (0,1,2):raise ValueError('resolution or guard')
    lib=Host(full=step==1)
    dst=OUT/name
    if dst.exists():raise FileExistsError(dst)
    table=movie_table(movie)
    if start<0 or count<=0 or start+count>len(table):raise ValueError('input range')
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=codec_tag_string,avg_frame_rate,r_frame_rate,nb_frames','-of','json',movie]))['streams'][0]
    fps=Fraction(probe['avg_frame_rate'])
    if (probe['codec_tag_string']!='aprn' or len(table)!=int(probe['nb_frames']) or
        fps!=Fraction(probe['r_frame_rate']) or fps not in (24,25,30,50)):
        raise ValueError('expected constant-rate X2V aprn')
    if shutil.disk_usage(OUT).free < 12*(W//step)*(H//step)*count+256*1024**2:
        raise OSError('not enough free space for the requested float sequence')
    report=dict(input=movie.name,grid=[W//step,H//step],rate=str(fps),transfer='linear',
        primaries='P3-D65',chromaticities=P3,white=1.0,guard=['off','CFA','CFA+daylight'][int(guard)],rolloff=False,
        method='OpenCV RGGB EA, 3x3 phase guard' if step==1 else f'{step}x{step} RGGB phase means',
        cv=cv2.__version__,files={p.name:sha(p) for p in (HERE/'exr.py',HERE/'full.c',HERE/'host.py',
            HERE/'check.c',HERE/'x2v_green.h',SRC/'display_shoulder.h',SRC/'oem_spotmap.c',DEC)},frames=[])
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        work=Path(td)
        for idx,raw,meta in read_frames(movie,start,count):
            if step==1:
                linear,n,touched=full(lib,raw,meta,guard)
            else:
                linear,flags,n=lib.scene(raw,meta,step,guard)
                touched=int(((flags&36)>0).sum()) if guard else 0
            row=write_frame(work/f'X2V.{idx:07d}.exr',linear,fps)
            row.update(index=idx,repairs=n,guardedPixels=touched,prrf=meta.tolist())
            report['frames'].append(row)
        if len(report['frames'])!=count:raise RuntimeError('incomplete export')
        (work/'sequence.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
        if dst.exists():raise FileExistsError(dst)
        work.rename(dst)
    return dst


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('movie',type=Path)
    parser.add_argument('name',help='new folder name within local-verification/drive-hdr-20261217/rolloff')
    parser.add_argument('--start',type=int,default=0,help='input index starting at zero')
    parser.add_argument('--count',type=int,default=1)
    parser.add_argument('--step',type=int,choices=(1,2,4),default=1,help='1: full raster; 2,4: phase averages')
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--no-guard',action='store_true',help='retain original colour on near-clipped samples')
    mode.add_argument('--daylight-green',action='store_true',help='opt in to the same-frame daylight green estimate')
    args=parser.parse_args()
    print(export(args.movie,args.name,args.start,args.count,args.step,
                 0 if args.no_guard else 2 if args.daylight_green else 1))
