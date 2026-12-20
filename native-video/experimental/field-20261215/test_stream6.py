"""Actual 3FR metadata + known shifts. No real exposure values are copied to public files."""
from stream6 import *
import simulate_six as sim
import numpy as np,time,hashlib
from contextlib import contextmanager
def sha_image(path):
    h=hashlib.sha256()
    with path.open('rb')as f:
        f.seek(4096)
        for b in iter(lambda:f.read(2<<20),b''):h.update(b)
    return h.hexdigest()
def setup(d):
    files=sorted((WORK/'six-low').glob('*.3FR'))
    assert len(files)==6
    scene=sim.tile()
    parts=[];offsets=[]
    for i,real in enumerate(files):
        with real.open('rb') as f:
            offset,info=sim.m.frame(f)
            assert info['width']==11656 and info['stride']==11904
            raw_offset=offset-2*(96*11904+128)
            f.seek(0)
            # Metadata only in a private temporary test, never an archived substitute for originals.
            part=d/f'f{i}.bin'
            with part.open('xb')as out:
                out.write(f.read(raw_offset))
                out.seek(offset)
                block=np.tile(sim.sample(scene,i,1),(1,12))[:,:11904].copy()
                block[:,11656:]=0xbeef
                for y in range(0,8742,1024):
                    out.write(memoryview(block[:min(1024,8742-y)]))
                out.truncate(raw_offset+210510336)
        parts.append(part);offsets.append(offset)
    return parts,offsets
@contextmanager
def change(files,offsets,index,box):
    z=np.memmap(files[index],dtype='<u2',mode='r+',offset=offsets[index],shape=(8742,11904))
    before=z[box].copy()
    try:
        z[box]=63000
        z.flush()
        yield
    finally:
        z[box]=before
        z.flush()
        del z
def test(d):
    files,offsets=setup(d)
    expected=json.loads((WORK/'native6/expected.json').read_text())
    old=WORK/'native6/auto6-host';new=OUT/'auto6-host'
    out=d/'trial.dng'
    report=dict(real_layout=True,pixels='simulated',checks={},times={'z8':[],'stream':[]})
    def run(exe,should_merge,dry=False,unchanged=True):
        start=time.perf_counter()
        res=subprocess.run([exe,'--check' if dry else '--test-fixture',out,*files],text=True,capture_output=True,timeout=50)
        dt=time.perf_counter()-start
        assert (res.returncode==0)==should_merge,(res.returncode,res.stdout,res.stderr,should_merge)
        assert out.exists()==(should_merge and not dry)
        assert not list(d.glob('*.partial.*'))
        if should_merge and not dry:
            assert out.stat().st_size==4096+expected['length']
            if unchanged:assert sha_image(out)==expected['image']
            out.unlink()
        if not should_merge:assert 'insufficient exposure' in res.stderr,res.stderr
        return round(dt,4)
    for j in range(4):
        for key,exe in ([('z8',old),('stream',new)][::(-1)**j]):
            dt=run(exe,True)
            report['times'][key].append(dt)
            print(key,dt,flush=True)
    for tag,index,box,allow in [('edge-start',3,np.s_[0:112,490:610],False),
                      ('middle-seam',5,np.s_[2642:2690:2,3210:3258:2],False),
                      ('blue-seam',4,np.s_[5271:5319:2,8771:8819:2],False),
                      ('last-stripe',1,np.s_[8620:8742,11500:11656],False),
                      ('two-sites',2,np.s_[3134:3136,6480:6482],True)]:
        with change(files,offsets,index,box):
            report['checks'][tag]=[run(old,allow,dry=True),run(new,allow,unchanged=False)]
            print(tag,report['checks'][tag],flush=True)
    report['match']=expected['image']
    (OUT/'paired.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':
    with tempfile.TemporaryDirectory()as td:test(Path(td))
