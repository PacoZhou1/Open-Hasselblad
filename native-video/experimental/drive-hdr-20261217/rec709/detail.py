"""Freeze a matched highlight region and alternate the true grades, no contrast boost."""
from render import *
ROI=[(984,66),(276,342),(0,0),(290,0)]
def reference(n):
    b=np.fromfile(OUT/(n+'.ref'),YUV)
    assert b.size==3*W*H
    a=b[:2*W*H].reshape(H,2*W)
    u,v=b[2*W*H:].reshape(2,H//2,W)
    return (a,u,v)
def source(n,ox,oy,j):
    q=[]
    for i,(a,k) in enumerate(zip(reference(n),(1,2,2))):
        x=(ox+j*W)//k;y=oy//k
        p=a[y:y+504//k,x:x+960//k]
        q.append(np.repeat(np.repeat(p,2,axis=0),2,axis=1))
        assert q[-1].shape==(1008//k,1920//k)
    return q

def run_detail():
    scenes=('木廊','湖面','栈道','远山')
    final=OUT/'X2V-Rec709-Detail.mov'
    note=[]
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        video=Path(d)/final.name
        with open_hevc(video,1920,1080,9) as proc:
            try:
                for (x,y),n,fid,location in zip(ROI,TAKES,MID,scenes):
                    a,b=(source(n,x,y,j) for j in (0,1))
                    ydiff=a[0].astype('i2')-b[0].astype('i2')
                    note.append(dict(clip=n,frame=fid,xy=[x,y],w=960,h=504,
                                     changed=float((ydiff!=0).mean()),min=int(ydiff.min()),max=int(ydiff.max())))
                    packets=[packet(q,caption(1920,72,[location+'     /     '+label],34)) for q,label in
                                [(a,'旧版  D2'),(b,'新版  A2')]]
                    for k in (0,1,0,1):
                        for _ in range(45):proc.stdin.write(packets[k])
                proc.stdin.close()
                assert proc.wait(timeout=48)==0
            finally:
                if proc.poll() is None:proc.kill()
        info=checks(video)
        assert info['nb_frames']=='720'
        video.replace(final)
    (OUT/'detail.json').write_text(json.dumps(dict(video=info,detail=note)))
    print(info,note,flush=True)
if __name__=='__main__':run_detail()
