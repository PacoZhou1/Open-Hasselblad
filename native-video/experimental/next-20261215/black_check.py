"""Test a per-phase black assumption against held-out rows, not a decoder lookup."""
import json,sys
import numpy as np
import merge as m
sys.path.insert(0,str(m.ROOT/'resources/toolchains/dng-validation-python'))
import rawpy
def evaluate(path):
    with path.open('rb')as f:off,info=m.frame(f)
    with rawpy.imread(str(path))as lib:
        a=np.memmap(path,dtype='<u2',mode='r',shape=(8842,11904),offset=off-2*(96*11904+128))
        assert np.array_equal(a,lib.raw_image)
        phase=lib.raw_pattern.ravel()
        assert phase.tolist()==[0,1,3,2]
        independent=np.asarray(lib.black_level_per_channel)[phase]
        def blocks(start,stop):
            b=a[start:stop,128:-120].reshape((stop-start)//2,2,5828,2)
            return b.transpose(0,2,1,3).reshape(-1,4)
        train=np.median(blocks(16,48),axis=0)
        test=np.median(blocks(48,80),axis=0)
        return dict(train=train.tolist(),test=test.tolist(),libraw=independent.tolist(),
            tag=info['black'][0],raw_values_match=True,
            left_padding_pct=round(100*float(np.mean(a[96:8838,8:104]==4096)),2),
            top_last_four=np.median(a[92:96,128:-120],axis=1).tolist(),
            green_split_holdout={k:float(abs((test[1]-test[2])-(v[1]-v[2])))for k,v in
                [('constant',np.zeros(4)),('train',train),('decoder',independent)]})
if __name__=='__main__':
    r=[evaluate(p)for p in sorted((m.ROOT/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))]
    assert len(r)==2
    print(r)
    m.OUT.mkdir(exist_ok=True,parents=True)
    (m.OUT/'ob.json').write_text(json.dumps(r,indent=2)+'\n')
