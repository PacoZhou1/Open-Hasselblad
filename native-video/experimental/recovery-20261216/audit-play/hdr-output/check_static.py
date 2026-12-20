"""Same light patch, unrelated surround and Bayer arrangement. No auto levels."""
import tempfile,json
from pathlib import Path
import numpy as np
from samples import H,W,pb,OUT
from verify import send,payload

def run():
    m=np.array([1,1,*np.linalg.inv(pb.TO_709).ravel(),8],dtype='f4')
    rgb=np.asarray([[.18,.18,.18],[.8,.8,.8],[1.1,1.1,1.1],[2,2,2],[3,3,3],[5,5,5],
                    [4,.2,.1],[.2,4,.1],[.2,.1,4],[.4,4,4],[4,.4,4],[4,4,.4]],dtype='f4')
    raw_cells=np.rint(256+rgb[:,[0,1,1,2]]*65279/8).astype('u2')
    ref=None;serial=0
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        for bayer in range(4):
            for ambient in (256,65535):
                serial+=1
                raw=np.full((H,W),ambient,dtype='<u2')
                for i,row in enumerate(raw_cells):
                    patch=row[np.arange(4)^bayer].reshape(2,2)
                    raw[4:8,4*i:4*i+4]=np.tile(patch,(2,2))
                a=send(Path(tmp),serial,0,payload(raw,m,[],bayer),'40000',True)
                rc={k:a[k][1,:len(rgb)] for k in ('base','gain','hlg')}
                if ref is None:ref=rc
                else:assert all(np.array_equal(ref[k],v)for k,v in rc.items())
        levels=ref['hlg'][:6,1].astype(int)
        assert (np.diff(levels)>0).all()
        assert all(np.argmax(ref['hlg'][6+i])==i for i in range(3))
        assert all(np.argmin(ref['hlg'][9+i])==i for i in range(3))
        result=dict(patches=len(rgb),contexts=serial,all_cfa_and_backgrounds_equal=True,
                    linear_levels=rgb[:6,1].round(2).tolist(),green_H4=levels.tolist(),
                    primary_dominance_preserved=True,secondary_minima_preserved=True)
        (OUT/'static.json').write_text(json.dumps(result,indent=2)+'\n')
        print(result)

if __name__=='__main__':run()
