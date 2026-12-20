"""Measured WB/CCM; synthetic uniform exposure ramps, including coloured emitters."""
import json
import numpy as np
from host import Host, HERE, OUT, AFTERNOON, W,H, read_frames,sha
from curves import pb
from daylight import y10


def main():
    lib=Host()
    for _,_,meta in read_frames(AFTERNOON/'145619/fullspeed.mov',count=1,archive=True):
        m=meta
    chips=dict(neutral=[1,1,1],blueSky=[.75,1,1.33],warm=[1.15,1,.84],leaf=[.45,1,.62],
               violet=[1.5,1,1.4],red=[1.7,.08,.03],blue=[.04,.03,1.8],green=[.03,1,.08],
               orange=[1.7,1,.18],yellow=[1.6,1,.05],cyan=[.05,1,1.6],magenta=[1.6,.05,1.4])
    ev=np.arange(901,dtype='f4')*.001+.8
    v=np.array(list(chips.values()),'f4')[:,None,:]*ev[None,:,None]
    src=np.clip(np.rint(v/np.array([m[0],1,m[1]],'f4')*65279+256),0,65535).astype('u2')
    cfa=np.zeros((H,W),'u2')+256
    # Six 4x4 cells per chip in height to avoid isolated DPC witnesses.
    for pos,c in enumerate([0,1,1,2]):
        plane=cfa[pos//2::2,pos%2::2]
        plane[:12*len(chips),:2*len(ev)]=src[...,c].repeat(12,0).repeat(2,1)
    rows=np.arange(len(chips))*6+3
    old,flags,n=lib.scene(cfa,m,4,1)
    new,_,n2=lib.scene(cfa,m,4,2)
    old,new,flags=[arr[rows,:len(ev)] for arr in [old,new,flags]]
    assert (old[flags&1!=0]==new[flags&1!=0]).all()
    y1=y10(lib.dctls(old,2)[1])
    y2=y10(lib.dctls(new,2)[1])
    target=pb.mul(v,pb.TO_P3@m[2:11].reshape(3,3))*m[11]
    actual=lambda a:a/np.maximum(.001,a.max(-1,keepdims=True))
    result=dict(scope='Synthetic WB-balanced linear chips using 145619 metadata. '
                      'Exposure multiplier 0.8..1.7 step .001. DPC counts apply to whole fixture.',
                sha=sha(HERE/'x2v_green.h'),repairs=[n,n2],chips={})
    for k,name in enumerate(chips):
        err1=abs(actual(old[k])-actual(target[k])).max(-1)
        err2=abs(actual(new[k])-actual(target[k])).max(-1)
        delta=abs(new[k]-old[k]).max(-1)
        if name in ('red','blue','green','orange','yellow','cyan','magenta'):
            assert not delta.any()
        result['chips'][name]=dict(maxChange=float(delta.max()),
            maxYStep10=[int(abs(np.diff(y[k])).max())for y in (y1,y2)],
            peakChromaError=[float(e.max())for e in (err1,err2)])
        print(name,result['chips'][name])
    (OUT/'stress.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':main()
