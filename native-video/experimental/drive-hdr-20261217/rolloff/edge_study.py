"""Compare same-frame clipping witnesses before and after averaging."""
import cv2
import numpy as np
from host import Host, AFTERNOON, OUT, read_frames
from curves import pb


def assess(a,m):
    cells=a.reshape(728,2,2,972,2,2)
    def phase(q):
        return q.transpose(0,2,1,3).reshape(728,972,4).astype('f4')
    q=phase(cells.mean(axis=(1,4),dtype='f4'))
    high=phase(cells.max(axis=(1,4)))
    r,g1,g2,b=np.moveaxis(q,-1,0)
    v=(np.stack([r,(g1+g2)*.5,b],-1)-256.)/65279.*np.array([m[0],1,m[1]],'f4')
    p3=(pb.TO_P3@m[2:11].reshape(3,3)).astype('f4')*m[11]
    rec=(pb.TO_709@m[2:11].reshape(3,3)).astype('f4')*m[11]
    src=pb.mul(v,p3)
    original,fade=pb.guard(src,pb.mul(v,rec),np.sort(q,-1))
    r,g,b=np.moveaxis(v,-1,0)
    s=pb.smooth
    lo=np.minimum(r,b)
    trust=(s(np.maximum(high[...,1],high[...,2]),64512,65408)*s(lo,.36,.68)*s(g,.30,.65)*
          s(lo/np.maximum(.001,np.maximum(r,b)),.34,.53)*(1-s(np.maximum(q[...,0],q[...,3]),59648,65408)))
    warm=s(lo,.90,1.25)*s(r/np.maximum(.001,b),.72,1.08)
    trust*=1-warm*s(lo,1.20,1.375)*s(g,.80,.97)
    alt=v.copy()
    alt[...,1]+=np.maximum(0,np.minimum(1.85*g,np.sqrt(np.maximum(0,r*b)))-g)*trust
    x=pb.mul(alt,p3)
    t=(fade*(1-trust*(1-warm)))[...,None]
    new=x+(x.max(-1,keepdims=True)-x)*t
    return original,new,trust,high


def patch(x):
    return np.rint(255*np.clip(x,0,1)**(1/2.2)).astype('u1')


def run():
    h=Host(full=True)
    rows=[]
    clips=dict(zip(['144643','174240','172827','145619'],[(503,27),(115,165),(0,45),(150,0)]))
    for name,(left,top) in clips.items():
        for idx,raw,m in read_frames(AFTERNOON/name/'fullspeed.mov',start=44,count=1,archive=True):
            a,_,n=h.scene(raw,m)
            b,_,n2=h.scene(raw,m,4,2)
            plane=raw.copy()
            assert h.lib.repair_full(plane.ctypes.data,h.sites.ctypes.data,h.sites.size)==n==n2
            old,new,trust,high=assess(plane,m)
            assert np.max(abs(a-old))<1e-5 and np.max(abs(b-new))<1e-5
            print(name,idx,'touched',int((trust>0).sum()),'safe',int(((trust>0)&(high.max(-1)<64512)).sum()))
            pair=[]
            for x in (a,b):
                y=pb.mul(x,(pb.TO_709@pb.P3).astype('f4'))
                p=patch(h.dctls(y,0)[0])
                pair.append(p[top:top+235,left:left+455])
                z=x.max(-1)
                pink=(np.minimum(x[...,0],x[...,2])-x[...,1])/np.maximum(.001,z)
                print(int(((pink>.12)&(z>.95)).sum()))
            rows.append(np.hstack(pair))
    assert cv2.imwrite(str(OUT/'edge-refined.jpg'),np.vstack(rows)[...,::-1],[cv2.IMWRITE_JPEG_QUALITY,96])


if __name__=='__main__':run()
