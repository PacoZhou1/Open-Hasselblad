"""Idle pre-LUT feasibility. No native output handle or display touched."""
from verify import *

HEADER=ROOT/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/x2v-bugfix-20261110/rx30tools/pv_raw.h'


class Idle:
    def __init__(self,d):
        lib=d/'idle.dylib'
        subprocess.run(['clang','-std=c11','-O3','-Wall','-Wextra','-Werror','-dynamiclib',
                        '-I',HEADER.parent,HERE/'idle.c','-o',lib],cwd=d,
                       env=dict(os.environ,TMPDIR=str(d),CLANG_MODULE_CACHE_PATH=str(d/'cache')),check=True)
        self.fun=ct.CDLL(str(lib)).idle_sum
        self.fun.argtypes=[ct.c_void_p,ct.c_size_t,ct.c_void_p,ct.c_size_t]
        self.buf=np.zeros(4+648*485*3,'<u2')

    def read(self,source):
        assert source.shape==(2946,3968) and source.dtype=='<u2' and source.flags.c_contiguous
        assert self.fun(source.ctypes.data,source.size,self.buf.ctypes.data,self.buf.nbytes)==0
        a,b=map(int,self.buf[:4].view('u4'))
        return self.buf[4:].reshape(485,648,3),a,b

def archive(idle):
    got=[]
    for p in sorted((LOCAL/'rawpair-20261017').glob('rawpair_*/source.u16')):
        raw=np.fromfile(p,'<u2').reshape(2946,3968)
        # Columns 3920..3967 are transport padding, not pixel data.
        assert not np.any(raw[32:2944,16:3904]&15)
        expected=np.zeros((485,648,3),'i4')
        for y in [0,1]:
            for x in [0,1]:
                expected[...,x+y]+=raw[34+y:2944:6,16+x:3904:2].reshape(485,648,3).sum(2,dtype='i4')
        value,a,b=idle.read(raw)
        assert np.array_equal(value,expected//[4,8,4])
        ob=np.hstack([raw[40+y:2944:6,2:14] for y in [0,1]])
        assert b==ob.size and a==int(ob.sum())
        got.append(dict(file=p.parent.name,exact_3channel_sums=True,ob=a/b,
                        recorded_black=json.loads((p.parent/'pair.json').read_text())['black']))
    # Equal RGB sums can conceal alternating clipped green sites.
    a=np.full((2946,3968),32768,'<u2')
    sample=idle.read(a)[0].copy()
    a[34::6,17:3904:2]=65520
    a[35::6,16:3904:2]=16
    assert np.array_equal(sample,idle.read(a)[0])
    return got


def peak(rgb,p):
    xyz=pb.mul((rgb-256.)/65279.*[p[0]*p[11],p[11],p[1]*p[11]],p[2:11].reshape(3,3))
    return pb.mul(xyz,pb.TO_P3).max(-1)


def test(idle):
    data=[]
    plane=np.zeros((2946,3968),'<u2')
    for key in NAMES:
        d=DATA/key
        ids,_=validate(d)
        for i,raw,p in frames(d/'subset.mov',ids):
            # First reduce decoded normalized codes to the 12-bit sample lattice.
            # Synthetic embedding estimates sampling error only, not actual ISP SOUT.
            raw=raw&0xfff0
            plane[32:2944,16:3904]=raw
            summed=idle.read(plane)[0].astype('f4')*(4/3)
            phase=raw[:2910,:].reshape(485,3,2,648,3,2).mean(axis=(1,4),dtype='f4')
            phase=phase.transpose(0,2,1,3).reshape(485,648,4)
            ref=np.stack([phase[...,0],(phase[...,1]+phase[...,2])*.5,phase[...,3]],-1)
            x=peak(ref,p)
            y=peak(summed,p)
            target=x>1
            positive=y>1
            data.append(dict(clip=key,index=i,ideal_positive=int(target.sum()),
                             missed=int((target&~positive).sum()),
                             spurious=int((~target&positive).sum()),
                             p99_abs_linear_peak=float(np.percentile(abs(x-y),99))))
    results={}
    for key in NAMES:
        values=[r for r in data if r['clip']==key]
        row={k:sum(v[k] for v in values) for k in ['ideal_positive','missed','spurious']}
        row.update(miss_pct=round(100*row['missed']/row['ideal_positive'],3) if row['ideal_positive'] else None)
        results[key]=row
    return results


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        worker=Idle(Path(td))
        info=dict(scope='Current pvr_frame holds three weighted sums of 12 samples out of 36. '
            'Two real source frames for validation; 24 quantized decoded proxies for sampling errors. '
            'No live WB, sensor AE or display output measured.',
            source_header=str(HEADER.relative_to(ROOT)),header_sha=sha(HEADER.read_bytes()),
            exact=archive(worker),same_sum_green_ambiguity=True,proxy=test(worker))
        (OUT/'idle.json').write_text(json.dumps(info,indent=2)+'\n')
        print(info)
