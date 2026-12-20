"""Decode real PRR payloads, not the synthetic PTS or an incomplete prefix."""
import json,struct,sys,zlib
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'high-iso-20261213'))
import numpy as np, dark_holdout as dh
from atoms import parse
from check import D
import subprocess as sp

def full(d):
    clip=d/Path((d/'clip').read_text().strip()).name
    assert clip.is_file() and clip.stat().st_size==int((d/'size').read_text())
    mov=parse(d)
    n=mov['frames']
    assert n>=2
    # Trial receipts can retain 32, 128 or 512 KiB. parse() has already
    # required a complete moov atom and a consistent final sample offset.
    retained=(d/'tail').read_bytes()
    assert 0<len(retained)<=clip.stat().st_size
    with clip.open('rb') as f:
        f.seek(-len(retained),2)
        tail=f.read()
        assert tail==retained
        s=struct.unpack_from('>'+str(n)+'I',tail,tail.rindex(b'stsz')+16)
        at=struct.unpack_from('>'+str(n)+'Q',tail,tail.rindex(b'co64')+12)
        for off,length in zip(at,s):
            f.seek(off)
            header=f.read(8)
            assert header[4:]==b'prrf' and int.from_bytes(header[:4],'big')==length
    ids=set()
    quantiles=[]
    with sp.Popen([dh.DEC,'-v','error','-xerror','-threads','4','-i',clip,'-fps_mode','passthrough',
            '-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'],stdout=sp.PIPE) as ff:
        for _ in range(n):
            b=ff.stdout.read(3888*2912*2)
            if len(b)!=3888*2912*2: raise RuntimeError('missing decoded frame')
            ids.add(zlib.crc32(b))
            x=np.frombuffer(b,'<u2').reshape(2912,3888)
            quantiles.append(np.percentile(x[::9,::9],[1,50,99]))
        assert ff.stdout.read(1)==b'' and ff.wait()==0
    m=dict(mov,frames_decoded=n,different_crc=len(ids),q1_50_99=np.median(quantiles,axis=0).tolist(),
           exposure=dh.tail(d/'tail'))
    (d/'verified.json').write_text(json.dumps(m,indent=2))
    print(m)
if __name__=='__main__':
    for tag in sys.argv[1:]: full(D/tag)
