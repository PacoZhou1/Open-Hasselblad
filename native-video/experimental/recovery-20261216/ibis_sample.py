"""Offline: extract selected complete ProRes RAW intra frames from verified X2V samples.
This cannot write to the camera; fetch must be supplied by the exclusive device owner."""
import json, re, struct, sys, tempfile, subprocess, hashlib
from pathlib import Path
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
sys.path.insert(0,str(HERE.parent/'next-20261215'))
from continuity import movie, num, chunk
DEC=ROOT/'local-verification/false-colour-20261110/decoder/ffmpeg'
def ranges(tail,size,meta,indices):
    total=meta['bytes']; n=meta['frames']
    length=movie(tail,size,n,meta['fps'],total)
    m=bytearray(tail[-length:])
    assert len(indices)>0 and len(indices)+2<=n and indices==sorted(set(indices))
    assert indices[0]>=0 and indices[-1]<n
    tab=m[8:]
    for key in (b'trak',b'mdia',b'minf',b'stbl'):tab=chunk(tab,key)
    z=chunk(tab,b'stsz'); o=chunk(tab,b'co64')
    assert num(o,8,'Q')==36
    return m,[(num(o,8+8*i,'Q'),num(z,12+4*i)) for i in indices]
def rebuild(target,head,m,samples,original):
    assert len(head)==36 and head[4:8]==b'ftyp' and num(head,0)==20
    assert head[32:36]==b'mdat' or head[24:28]==b'mdat'
    count=len(samples)
    def put(p,v):struct.pack_into('>I',m,p,v)
    def idx(name):
        p=m.index(name); assert p==m.rindex(name)
        return p
    positions=[]; pos=36
    for data in samples:
        assert len(data)>128 and num(data,0)==len(data) and data[4:8]==b'prrf'
        positions.append(pos)
        pos+=len(data)
    assert pos<2**32
    assert not any(x in m for x in (b'ctts',b'edts',b'stss'))
    assert num(m,idx(b'stsc')+8)==1 and num(m,idx(b'stsc')+16)==1
    for typ,step,header,values in [(b'stsz',4,20,list(map(len,samples))),(b'co64',8,16,positions)]:
        p=idx(typ)-4
        assert num(m,p)==header+step*original
        put(p,header+step*count);put(p+header-4,count)
        struct.pack_into('>'+str(count)+('Q' if step==8 else 'I'),m,p+header,*values)
        off=p+header+step*count
        size=step*(original-count)
        m[off:off+size]=struct.pack('>I4s',size,b'free')+b'\0'*(size-8)
    t=idx(b'stts'); step=num(m,t+16)
    put(t+12,count)
    for typ in (b'mvhd',b'mdhd',b'tkhd'):
        p=idx(typ)
        assert m[p+4]==0
        at=p+(24 if typ==b'tkhd' else 20)
        assert num(m,at)==step*original
        put(at,step*count)
    with target.open('xb') as out:
        out.write(head[:20]+struct.pack('>I4sI4s',8,b'wide',pos-28,b'mdat'))
        for data in samples:out.write(data)
        out.write(m)
    return movie(m,target.stat().st_size,count,num(m,idx(b'mdhd')+16)//step,pos-36)

def green(path,count):
    result=[]
    with subprocess.Popen([DEC,'-v','error','-xerror','-threads','4','-i',path,
                           '-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1'],
                          stdout=subprocess.PIPE) as p:
        n=3888*2912*2
        for i in range(count):
            b=p.stdout.read(n)
            assert len(b)==n
            a=np.frombuffer(b,'<u2').reshape(2912,3888)
            y=(a[::2,1::2].astype('f')+a[1::2,::2])/2.
            result.append((hashlib.sha256(b).hexdigest(),y))
        assert not p.stdout.read(1) and p.wait()==0
    return result

def measure(target,indices,reference):
    import cv2
    sys.path.insert(0,str(HERE/'audit-af'))
    from optical import shift
    material=green(target,len(indices))
    ref=material[indices.index(reference)][1]
    lo,hi=np.percentile(ref,[2,99.75])
    if hi-lo<200:raise ValueError('Insufficient range in the reference')
    def mono(x):
        return np.clip((cv2.GaussianBlur(x,(5,5),1.0)-lo)*(230./(hi-lo))+12,0,255).astype('u1')
    y=mono(ref)
    pts=cv2.goodFeaturesToTrack(y,900,.01,10)
    if pts is None or len(pts)<30:raise ValueError('Insufficient texture')
    result={}
    for idx,(sha,frame) in zip(indices,material):
        candidate=mono(frame)
        r=shift(y,candidate,pts)
        if r:
            dx,dy,theta,scale,n=r
            # green() uses 2x2 Bayer cells. Report displacement in sensor pixels.
            result[idx]=dict(dx=float(dx*2),dy=float(dy*2),angle=float(theta),
                             scale=float(scale),inliers=int(n),sha=sha)
        else:result[idx]=None
    return dict(ref=reference,notes='No optical gain claim. No source clock interpolation.',frames=result)
