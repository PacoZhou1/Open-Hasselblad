"""SDR grade from the archived compressed RAW packets, without going through HLG."""
import ctypes as C, os, sys, json, subprocess as sp, tempfile, hashlib, time
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'rolloff'))
from host import ROOT, SRC, SITES, AFTERNOON, DEC, read_frames, sha
OUT=ROOT/'local-verification/drive-hdr-20261217/rec709'
OUT.mkdir(exist_ok=True,parents=True)
H,W=1456,1944
TAKES=('144643','174240','172827','145619')
MID=[190,193,1174,124]
YUV='<u2'
def load():
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        lib=Path(d)/'rec709.dylib'
        sp.run(['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-dynamiclib',
            '-I',SRC,'-I',HERE.parent/'rolloff',HERE/'compare.c',SRC/'oem_spotmap.c',
            '-o',lib],check=True,env={**os.environ,'TMPDIR':d,'CLANG_MODULE_CACHE_PATH':d})
        x=C.CDLL(str(lib))
    v=C.c_void_p
    x.init709.restype=None
    x.pair709.argtypes=[v,v,v,C.c_int,v,v,v,v]
    x.pair709.restype=C.c_int
    x.init709()
    return x
def addr(a):return a.ctypes.data
def planes(width,height):
    return [np.empty((height//co,width//co),YUV) for co in [1,2,2]]

def caption(width,height,labels,size):
    # Neutral vector type strip: all glyphs sit outside the sample region.
    from PIL import Image,ImageDraw,ImageFont
    font=ImageFont.truetype('/System/Library/Fonts/STHeiti Medium.ttc',size,index=1)
    a=Image.new('L',(width,height),12);draw=ImageDraw.Draw(a)
    for i,word in enumerate(labels):
        x0,y0,x1,y1=draw.textbbox((0,0),word,font=font)
        cx=width*(i+.5)/len(labels)
        draw.text((round(cx-(x1+x0)*.5),round((height-y0-y1)*.5)),word,font=font,fill=229)
    y,u,v=planes(width,height)
    y[:]=np.rint(64+np.asarray(a,'f4')*(876/255))
    u.fill(512);v.fill(512)
    return y,u,v
def open_hevc(p,width,height,crf):
    flags='pools=12:frame-threads=5:log-level=error:repeat-headers=1:colorprim=1:transfer=1:colormatrix=1:range=limited:chromaloc=1:keyint=30:bframes=3:aq-mode=2'
    attrs=['-colorspace','bt709','-color_trc','bt709','-color_primaries','bt709',
           '-color_range','tv','-chroma_sample_location','center']
    return sp.Popen(['ffmpeg','-nostdin','-v','error','-xerror','-f','rawvideo','-pixel_format','yuv420p10le',
        '-video_size',f'{width}x{height}','-framerate','30',*attrs,'-i','pipe:0','-vf','setsar=1',
        '-an','-map_metadata','-1','-c:v','libx265','-pix_fmt','yuv420p10le','-preset','veryfast',
        '-crf',str(crf),'-x265-params',flags,*attrs,'-tag:v','hvc1','-movflags','+faststart+write_colr',
        '-video_track_timescale','30000',p],stdin=sp.PIPE)
def packet(frame,footer):
    return b''.join(data.tobytes()+tail.tobytes() for data,tail in zip(frame,footer))
def checks(p):
    f=json.loads(sp.check_output(['ffprobe','-v','error','-show_streams','-of','json',p]))['streams'][0]
    assert [f[k] for k in ('codec_name','codec_tag_string','pix_fmt','color_primaries','color_transfer','color_space',
            'color_range','avg_frame_rate')]==['hevc','hvc1','yuv420p10le','bt709','bt709','bt709','tv','30/1'],f
    return {k:f[k] for k in ('width','height','duration','nb_frames','pix_fmt','color_primaries','color_transfer','color_space')}
def run():
    lib=load()
    sites=np.array(sorted(set(json.loads(SITES.read_text())[0])),'u4')
    assert sites.size==5091
    assert sha(SRC/'display_shoulder.h')=='99af8b5ae0bf630bac26ebd1a62b4d78a5627aa45ad2351eaf28017720524b63'
    assert sha(HERE.parent/'rolloff/x2v_rolloff.h')=='893338025dae9d7af4788ba960bb891b1c46bb5fbeeecaef6378216ce1ec779f'
    footer=caption(2*W,80,('旧版   D2','新版   A2'),39)
    pair=planes(2*W,H)
    metric=np.zeros((3,2047),'u8')
    meta={'decoder':sha(DEC),'scope':'2x2 RAW cells; fixed common CFA fade before D2/A2 curves; BT.709 1-1-1 SDR. No daylight repair.','scenes':{}}
    final=OUT/'X2V-Rec709-AB.mov'
    with tempfile.TemporaryDirectory(dir=OUT)as tmp:
        mov=Path(tmp)/final.name
        with open_hevc(mov,2*W,H+80,10)as proc:
            try:
                for name,mid in zip(TAKES,MID):
                    summary=np.zeros_like(metric);sample_ids=[];key=set();changes=0
                    for fid,raw,m in read_frames(AFTERNOON/name/'fullspeed.mov',archive=True):
                        buf=raw.copy()
                        n=lib.pair709(addr(buf),addr(m),addr(sites),sites.size,*[addr(f)for f in pair],addr(metric))
                        assert n>=0 and metric.sum()==W*H and metric[0].sum()==metric[0,1023],(name,fid,n)
                        summary+=metric
                        changes+=n
                        sample_ids.append(fid)
                        key.add(hashlib.sha256(m.tobytes()).hexdigest())
                        if fid==mid:
                            assert all(64<=a.min()<=a.max()<=hi for a,hi in zip(pair,[940,960,960]))
                            (OUT/(name+'.ref')).write_bytes(b''.join(a.tobytes()for a in pair))
                        proc.stdin.write(packet(pair,footer))
                    assert len(key)==1 and len(sample_ids)==90
                    mdata=dict(first=sample_ids[0],last=sample_ids[-1],repairs=changes,metadata=key.pop(),
                               before_minus_after_Y_10bit=[{str(i-1023):int(k) for i,k in enumerate(x) if k} for x in summary],max_drop=int(np.where(summary.sum(0)>0)[0][-1])-1023,
                               unchanged_fraction=float(summary[:,1023].sum()/summary.sum()))
                    print(name,mdata['max_drop'],round(mdata['unchanged_fraction'],5),flush=True)
                    meta['scenes'][name]=mdata
                proc.stdin.close()
                assert proc.wait(timeout=50)==0
            finally:
                if proc.poll() is None:proc.kill()
        meta['video']=checks(mov)
        assert meta['video']['nb_frames']=='360'
        mov.replace(final)
    (OUT/'render.json').write_text(json.dumps(meta,separators=(',',':')))
    print(final,meta['video'],flush=True)
if __name__=='__main__':run()
