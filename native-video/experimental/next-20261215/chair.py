"""Independent RGB proxy from a still, using the existing x3 sampling model."""
import sys
from holdout_green import *
sys.path.insert(0,str(HERE.parent/'weave-sampling-20261214'))
from forward import cases,source,chroma,encode,CAM
def chair(s,neutral):
    a=[];truth=[]
    for f in cases(s,'x3',neutral,True):
        assert f['x']%2==0 and f['y']%6==0
        for y in (30,114,198):
            for x in (72,178):
                a.append(f['raw'][y:y+96,x:x+160])
                truth.append(f['truth'][y:y+96,x:x+160])
    a=np.stack(a)
    tgt=np.stack(truth).astype('f4')
    def metrics(b):
        out=[]
        for z in b:
            rgb=cv2.cvtColor(z,cv2.COLOR_BayerRGGB2RGB_EA)
            out.append(encode(cv2.transform((rgb.astype('f4')-256.)/65279.,CAM)))
        err=np.stack(out).astype('f4')[:,8:-8,8:-8]-tgt[:,8:-8,8:-8]
        u=err@np.float32([.2126,.7152,.0722])
        c=err[...,[0,2]]-u[...,None]
        return dict(Y=rms(u),C=rms(c),C_change=rms(np.diff(c.reshape(18,6,*c.shape[1:]),axis=0)))
    return {k:dict(metrics(b),different_from_clear_mosaic=int(np.sum(b!=a)),samples=int(a.size)) for k,b in masked(a).items()}
if __name__=='__main__':
    s,_=source()
    data={tag:chair(s,tag=='grey') for tag in ['colour','grey']}
    print(data)
    (OUT/'chair.json').write_text(json.dumps(data,indent=2)+'\n')
