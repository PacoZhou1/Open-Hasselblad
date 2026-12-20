"""Private, offline comparison from complete sequential X2V PRR samples.
The reference is the P3 base alone under the same fixed viewing transform,
not a second grading or a reference display calibration.
"""
import contextlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import hashlib
import numpy as np

SRC_DIR=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(SRC_DIR/'audit-play/hdr-output'))
from afternoon import sample,digest
from verify import payload,send
from samples import frames,Renderer,SRC,pb,LOCAL,OUT
CAPTURES=LOCAL/'recovery-20261216/afternoon'
DEST=CAPTURES/'screening'
INPUTS=('144643','174240','172827','145619')
W,H,F=972,728,30
HEADROOM=2.


def to_planes(rgb):
    """Non-constant luminance BT.2020, narrow-range 10-bit 4:2:0, centered."""
    r,g,b=np.moveaxis(rgb,-1,0)
    y=r*.2627+g*.678+b*.0593
    cb=(b-y)*(.5/(1-.0593))
    cr=(r-y)*(.5/(1-.2627))
    def subsample(a):
        return ((a[::2,::2]+a[1::2,::2])+(a[::2,1::2]+a[1::2,1::2]))*.25
    def q(a):
        return np.rint(a).astype('<u2').tobytes()
    return q(y*876+64)+q(subsample(cb)*896+512)+q(subsample(cr)*896+512)

def unit():
    for a,expected in [(0,(64,512,512)),(1,(940,512,512))]:
        plane=to_planes(np.full((2,2,3),a,dtype='f'))
        assert tuple(np.frombuffer(plane,dtype='<u2')[[0,4,5]])==expected
    assert np.isclose(pb.hlg(np.array([1/12.]))[0],.5)
    assert np.isclose(pb.hlg(np.array([1.]))[0],1)

@contextlib.contextmanager
def hevc(path,width):
    flags='pools=4:frame-threads=2:log-level=error:colorprim=9:transfer=18:colormatrix=9:range=limited:chromaloc=1:repeat-headers=1:keyint=30:bframes=3'
    cmd=['ffmpeg','-nostdin','-hide_banner','-loglevel','error','-f','rawvideo',
         '-pix_fmt','yuv420p10le','-s',f'{width}x{H}','-r',str(F),'-i','pipe:0','-an',
         '-vf','setsar=1','-colorspace','bt2020nc','-color_primaries','bt2020',
         '-color_trc','arib-std-b67','-color_range','tv','-chroma_sample_location','center',
         '-c:v','libx265','-preset','fast','-crf','12','-x265-params',flags,'-tag:v','hvc1',
         '-movflags','+faststart+write_colr','-y',str(path)]
    p=subprocess.Popen(cmd,stdin=subprocess.PIPE)
    try:
        yield p.stdin
        p.stdin.close()
        if p.wait(timeout=65): raise RuntimeError('encode')
    finally:
        if p.poll() is None: p.kill();p.wait()

def checked(d,j):
    names=j['indices']
    assert names==list(range(names[0],names[0]+90)) and j['fps']==F
    assert j['source']=='X2V_PRR_20261216_'+d.name
    src=(d/'tail').read_bytes()
    subset=(d/'fullspeed.mov').read_bytes()
    for k,i in enumerate(names):
        assert sample(src,i)==j['loc'][k]
        off,z=sample(subset,k)
        assert z==j['loc'][k][1] and digest(subset[off:off+z])==j['sha256'][k]
    return names

def render(d,j,ren,tmp):
    names=checked(d,j)
    for i,m,p in frames(d/'fullspeed.mov',names):
        with tempfile.TemporaryDirectory(dir=tmp) as sandbox:
            a=send(Path(sandbox),1,i,payload(m,p,ren.sites),int(HEADROOM*10000))
            assert a['info']['hdrReady'] and a['info']['hlg']
            base=a['base'].astype('f')/255
            # No extra gain. Same BT.2020, same white point and system headroom.
            left=pb.hlg(pb.mul(base**2.2,pb.M.astype('f'))*2**-HEADROOM)
            right=a['hlg'].astype('f')/1023
            y0=(left*np.array([.2627,.678,.0593],'f')).sum(-1)
            y1=(right*np.array([.2627,.678,.0593],'f')).sum(-1)
            diff=y1-y0
            gain=a['gain'][...,0]
            flat=diff[gain==0]
            assert flat.size>100
            r=dict(source=d.name,frame=i,repairs=a['info']['repairs'],
                   peaks=int(a['info']['aboveWhite']),limit=a['info']['limited'],
                   white_delta_p99=float(np.percentile(diff,99)),
                   zero_gain_median=float(np.median(flat)),gain_mean=float(gain.mean()),
                   metadata=digest(p.tobytes()))
            yield left,right,r

def seal(path):
    """Match the QuickTime visual sample entry to the verified x265 VUI."""
    proc=subprocess.run(['ffmpeg','-v','trace','-i',path,'-c','copy','-frames:v','1',
                         '-bsf:v','trace_headers','-f','null','-'],stderr=subprocess.PIPE,check=True)
    for key,v in [('colour_primaries',9),('transfer_characteristics',18),('matrix_coefficients',9)]:
        rows=[l for l in proc.stderr.decode().splitlines() if 'trace_headers' in l and key in l]
        assert rows and all(l.rstrip().endswith('= '+str(v)) for l in rows)
    data=path.read_bytes()
    key=b'\x00\x00\x00\x12colrnclc'
    assert data.count(key)==1 and data.index(b'hvcC')<data.index(key)<data.index(b'mdat')
    i=data.index(key)+len(key)
    desired=bytes.fromhex('000900120009')
    if data[i:i+6]!=desired:
        assert data[i:i+6]==bytes.fromhex('000200020009')
        with path.open('r+b') as f:
            f.seek(i)
            assert f.write(desired)==6
    assert path.read_bytes()==data[:i]+desired+data[i+6:]

def export(inputs=INPUTS):
    unit()
    DEST.mkdir(exist_ok=True,parents=True)
    doc=dict(assumedPanelHeadroomStops=HEADROOM,timeline=list(inputs),fps=F,
             rendererSHA256=pb.sha(OUT/'frame'),rawDecoderSHA256=pb.sha(pb.DEC),frames=[])
    with tempfile.TemporaryDirectory(dir=DEST) as tmp:
        tmp=Path(tmp)
        ren=Renderer(tmp,src=SRC)
        files=[tmp/'X2V-HLG.mov',tmp/'X2V-AB-HLG.mov']
        with hevc(files[0],W) as one, hevc(files[1],2*W) as both:
            for name in inputs:
                d=CAPTURES/name
                j=json.loads((d/'fullspeed.json').read_text())
                for left,right,row in render(d,j,ren,tmp):
                    if len(doc['frames'])%30==0:print(name,row['frame'],flush=True)
                    full=to_planes(right)
                    both.write(to_planes(np.concatenate([left,right],axis=1)))
                    one.write(full)
                    doc['frames'].append(row)
        for f in files:seal(f)
        doc['files']={f.name:pb.sha(f) for f in files}
        for f in files:f.replace(DEST/f.name)
        (tmp/'sources.json').write_text(json.dumps(doc,indent=2)+'\n')
        (tmp/'sources.json').replace(DEST/'sources.json')
        print(doc['files'],flush=True)
if __name__=='__main__':export()
