"""Render clean passes and a synchronized, captioned quad. No media from a previous SDR/HLG output."""
from pathlib import Path
import os,sys,json,struct,subprocess as sp,tempfile,hashlib
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from render import TAKES,MID,H,W,caption,packet,checks,sha
out=HERE.parents[4]/'local-verification/drive-hdr-20261217/rec709-strengths'
scr=out/'scratch'
names=['00-D2','01-Light','02-Reference','03-Strong','4Up','Detail']
labels=['D2    原版','01    轻','02    中','03    强']
def path(k):
    return out/('X2V-709-'+names[k]+'.mov')
attrs=['-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv','-chroma_sample_location','center']
sps='hevc_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0:chroma_sample_loc_type=1'
def encode_args(p,w,h,software=False):
    v=['ffmpeg','-nostdin','-v','error','-xerror','-f','rawvideo','-pixel_format','yuv420p10le',
       '-video_size',f'{w}x{h}','-framerate','30',*attrs,'-i','pipe:0','-an','-map_metadata','-1']
    if not software:
        v+=['-vf','setsar=1,format=p010le','-c:v','hevc_videotoolbox','-profile:v','main10','-prio_speed','0',
              '-q:v','88','-g','30','-pix_fmt','p010le','-bsf:v',sps]
    else:
        v+=['-vf','setsar=1','-c:v','libx265','-pix_fmt','yuv420p10le','-preset','veryfast','-crf','10',
            '-x265-params','pools=7:frame-threads=3:log-level=error:repeat-headers=1:colorprim=1:transfer=1:colormatrix=1:range=limited:chromaloc=1:keyint=30:bframes=3']
    return v+[*attrs,'-tag:v','hvc1','-movflags','+faststart+write_colr','-video_track_timescale','30000',p]

def seal(p):
    # Some local muxers leave two nclc fields "unspecified" on a hardware
    # encode. The incoming signal and the HEVC bitstream are already 709.
    with p.open('r+b') as f:
        h=f.read(1024*1024)
        i=h.index(b'colr',h.index(b'hvcC'))
        assert h[i+4:i+8]==b'nclc' and i<h.find(b'mdat')
        before=struct.unpack_from('>HHH',h,i+8)
        assert before in ((2,2,1),(1,1,1))
        if before!=(1,1,1):
            f.seek(i+8)
            assert f.write(struct.pack('>HHH',1,1,1))==6
def planes(view):
    return (view[:H],*view[H:].reshape(2,H//2,W//2))
def inp(name,k):
    p=scr/name/f'{k}.yuv'
    assert p.stat().st_size==90*3*H*W
    return np.memmap(p,dtype='<u2',mode='r',shape=(90,H*3//2,W))

def combine(chans,rows):
    return b''.join(np.vstack((np.hstack((chans[0][p],chans[1][p])),rows[0][p],
                                np.hstack((chans[2][p],chans[3][p])),rows[1][p])).tobytes()
                    for p in range(3))
def half(a):
    return (a[::2,::2]+a[::2,1::2]+a[1::2,::2]+a[1::2,1::2]+2)>>2

def quad():
    rows=[caption(W,48,labels[j:j+2],26)for j in [0,2]]
    for name in TAKES:
        stacks=[inp(name,k) for k in range(4)]
        for fi in range(90):
            data=[[half(a) for a in planes(z[fi])]for z in stacks]
            yield combine(data,rows)
def clean(k):
    for name in TAKES:
        z=inp(name,k)
        for frame in z:yield frame
def write(k,source,w,h,n,software=False):
    with tempfile.TemporaryDirectory(dir=scr) as tmp:
        p=Path(tmp)/path(k).name
        with sp.Popen(encode_args(p,w,h,software),stdin=sp.PIPE) as q:
            f=0
            try:
                for frame in source:
                    if not isinstance(frame,bytes):
                        assert frame.flags.c_contiguous
                        frame=memoryview(frame).cast('B')
                    assert len(frame)==3*w*h
                    assert q.stdin.write(frame)==len(frame)
                    f+=1
                q.stdin.close()
                assert q.wait(timeout=45)==0 and f==n
            finally:
                if q.poll() is None:q.kill()
        seal(p)
        m=checks(p)
        assert int(m['nb_frames'])==n and m['width']==w and m['height']==h
        print(p.name,p.stat().st_size,m,flush=True)
        p.replace(path(k))
if __name__=='__main__':
    for item in sys.argv[1:]:
        k=int(item)
        if k==4:write(4,quad(),W,H+96,360)
        elif 0<=k<=3:write(k,clean(k),W,H,360)
        else:raise ValueError(k)
