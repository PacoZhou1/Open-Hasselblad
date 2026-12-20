"""Offline evidence for the 30p 08:22:24 clip. Never assume constant PTS prove capture."""
from pathlib import Path
import sys,json,struct,hashlib
import numpy as np
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
LOCAL=ROOT/'local-verification'
OUT=LOCAL/'drive-hdr-20261217'
CASE=OUT/'incident-082224'
NAME='X2V_PRR_20261217_082224'
MOV=CASE/(NAME+'.mov')
PIN='1498b34a396ae78183180cfb4d32aca737b1ae2694c617f2cb6cd3a5732bf6ab'
sys.path[:0]=[str(HERE.parent/'rolloff'),str(HERE.parents[1]/'next-20261215')]
import continuity,host

def data():
    import cv2 as cv
    cv.setNumThreads(2)
    cv.setRNGSeed(12)
    video=np.empty((544,364,486),np.uint8)
    for i,r,g in host.read_frames(MOV):
        green=np.add(r[::2,1::2],r[1::2,::2],dtype=np.float32)/2
        v=cv.resize(green,(486,364),interpolation=cv.INTER_AREA)
        video[i]=np.clip(np.sqrt(v/65535)*285,0,255)
    assert i==543
    return video

def flow(a):
    import cv2 as cv
    cv.setNumThreads(2)
    cv.setRNGSeed(12)
    pairs=[]
    for i in range(1,len(a)):
        x,y=a[i-1],a[i]
        p=cv.goodFeaturesToTrack(x,900,.006,6)
        d,st,err=cv.calcOpticalFlowPyrLK(x,y,p,None,winSize=(25,25),maxLevel=4)
        keep=(st.ravel()==1)&(err.ravel()<16)
        src,dst=p[keep].reshape(-1,2),d[keep].reshape(-1,2)
        if len(src)<15:continue
        M,inl=cv.estimateAffinePartial2D(src,dst,ransacReprojThreshold=1.5)
        if M is None:continue
        dx,dy=M@[243.,182.,1.]-[243.,182.]
        pairs.append(dict(between=[i,i+1],seconds=i/30,dx=round(float(dx),4),dy=round(float(dy),4),
            inliers=int(inl.sum()),features=len(p),median=float(np.median(np.linalg.norm(dst-src,axis=1))),
            diff=float(np.abs(x.astype(np.int16)-y).mean())))
    return pairs

def report():
    day=json.loads((CASE/'day.json').read_text())
    m=day[NAME]
    assert json.loads((CASE/(NAME+'.json')).read_text())==m and host.sha(MOV)==PIN
    assert m['seen']==m['frames']+m['dropped']+m['lost']==553 and m['slot_wait_timeout']==m['dropped']==9
    assert m['prepare_failure_stage']==2 and m['raw_gap_before_id']==0
    table=host.movie_table(MOV)
    with MOV.open('rb') as f:
        for offset,n in table:
            f.seek(offset)
            assert f.read(8)==struct.pack('>I4s',n,b'prrf')
        f.seek(-2*1024*1024,2)
        moov=continuity.movie(f.read(),MOV.stat().st_size,m['frames'],m['fps'],m['bytes'])
    rows=[dict(name=k,**v) for k,v in day.items() if v.get('fps')==30 and v.get('fourcc')=='aprn']
    after=[r for r in rows if r['dropped']+r['lost']]
    upstream=[r for r in rows if r['raw_gap_after_id']>r['raw_gap_before_id']+1]
    assert all(x['seen']==x['frames']+x['lost']+x['dropped'] for x in rows)
    brief=dict(total=len(rows),samples=sum(x['seen'] for x in rows),postDeltas={x['name'][-6:]:x['dropped']+x['lost'] for x in after},
        upstreamMinimum={x['name'][-6:]:x['raw_gap_after_id']-x['raw_gap_before_id']-1 for x in upstream})
    assert all(x['prepare_failure_stage']==2 and x['slot_wait_timeout']==x['dropped'] for x in after)
    cum=np.array([x[0] for x in table]+[MOV.stat().st_size-moov],np.int64)
    assert list(np.diff(cum))==[x[1]for x in table]
    out=cum//4096*4096
    hits=np.argwhere((cum[:,None]-out[None,:])==m['queue_max']).tolist()
    assert hits==[[6,1]]
    assert int(cum[6]-out[1])<32*2**20<int(cum[7]-out[1])
    limits={}
    for length in [5,6,11,15,17,19,20,21,22]:
        w=cum[length:]-out[:-length]
        limits[length]=dict(first=int(w[1]),worst=int(w.max()),worstStart=int(w.argmax()))
    np.diff(cum).astype('<u4').tofile(CASE/'sizes.u32')
    pixels=CASE/'greens.npy'
    a=np.load(pixels,mmap_mode='r') if pixels.exists() else data()
    assert a.shape==(544,364,486)
    edges=flow(a)
    first=max((e for e in edges if e['seconds']<=2.),key=lambda e:e['diff'])
    assert first['between']==[12,13] and first['inliers']>=700
    (CASE/'motion.json').write_text(json.dumps(edges)+'\n')
    result=dict(mov=NAME,sha256=PIN,frames=len(table),decoded=len(a),motionPairs=len(edges),
        rawCallbackSeconds=m['source_span_raw']/1e6,movDuration=m['frames']/30,
        day=brief,firstTwoSecondsBiggestChange=first,
        occupancy=dict(matches=hits,peak=m['queue_max'],wouldRequire=int(cum[7]-out[1]),windows=limits),
        note="Motion suggests a discontinuity, not exact identities of nine missing captures. Sizes of missing packets are unknown.")
    (CASE/'report.json').write_text(json.dumps(result,indent=2)+'\n')
    print(brief,first,len(edges),flush=True)
if __name__=='__main__':report()
