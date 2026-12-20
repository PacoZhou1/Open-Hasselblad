"""Exercise file boundaries, not just the arithmetic of the row kernel."""
from simulate_six import *
import os
from unittest import mock

def run():
    s=dict(spec(),width=4288,height=4128,stride=4320)
    checks=[]
    with tempfile.TemporaryDirectory() as td,contextlib.ExitStack() as stack:
        root=Path(td);lib=m.build(root)
        src=tile()
        paths=[root/f'{i}.test' for i in range(6)]
        for i,p in enumerate(paths):
            with p.open('xb')as f:
                f.write(b'not-a-3fr' + b'0' * 119)
                a=np.tile(sample(src,i,-1),(5,5))[:s['height'],:s['stride']].copy()
                f.write(memoryview(a))
        fs=[stack.enter_context(p.open('rb')) for p in paths]
        def merge(out):
            return m.assemble(fs,[128]*6,s,out,True,lib)
        output=root/'candidate.dng'
        def reject(test,error):
            try:merge(output)
            except (ValueError,OSError) as e:
                assert error in str(e),(test,str(e))
                assert not output.exists() and not list(root.glob('.x2v-six-*'))
                checks.append(test)
            else:raise AssertionError(test)
        result=merge(root/'already.dng')
        assert result['checks']['dx']==-1
        checks.append('reverse-x')
        fs[1],fs[2]=fs[2],fs[1]
        reject('wrong order','wrong order')
        fs[1],fs[2]=fs[2],fs[1]
        last=fs[5]
        fs[5]=fs[4]
        reject('duplicate','same source')
        fs[5]=last
        with mock.patch.object(m.shutil,'disk_usage',return_value=type('disk',(),dict(free=0))()):
            reject('low space','free space')
        # One small area between the registration patches. The exposure
        # check sees it even though none of the nine patches overlaps it.
        shape=(s['height'],s['stride'])
        a=np.memmap(paths[5],dtype='<u2',offset=128,shape=shape,mode='r+')
        roi=a[1280:1472,1320:1512]
        orig=roi.copy()
        roi[:]=np.minimum(65535,orig.astype('int32')+12000)
        reject('local outside 9 tiles','motion or local')
        roi[:]=orig
        intact=a.copy()
        a[:]=np.minimum(65535,np.rint(4096+(intact.astype('float32')-4096)*1.15)).astype('<u2')
        reject('15% gain change','exposure')
        a[:]=intact
        a.flush()
        with mock.patch.object(m,'stream',side_effect=OSError('write interruption')):
            reject('interruption','write interruption')
        normal=m.check_file
        def race(path,spec):
            normal(path,spec)
            output.write_bytes(b'unchanged')
        with mock.patch.object(m,'check_file',side_effect=race):
            try:merge(output)
            except FileExistsError:pass
            else:raise AssertionError('concurrent creation overwritten')
            assert output.read_bytes()==b'unchanged'
            checks.append('collision at commit')
        output.unlink()
        with mock.patch.object(m,'check_file',side_effect=lambda p,s:os.utime(paths[1],None)):
            reject('changed while reading','input modified')
        # C layer refuses truncated sources and source/output aliasing even
        # if called without the Python guards.
        import ctypes as c
        def trial(inputs,output):
            req=m.Layout((c.c_int*7)(*inputs,output),(c.c_uint64*7)(*[128]*6,0),s['width'],
                         s['height'],s['stride'],-1,(c.c_uint8*4)(0,1,3,2))
            return lib.x2v_auto6_fd(c.byref(req))
        fds=[f.fileno()for f in fs]
        assert trial(fds,fds[0])==-12
        with tempfile.TemporaryFile() as corrupt, tempfile.TemporaryFile() as dest:
            assert trial(fds[:5]+[corrupt.fileno()],dest.fileno())==-13 and dest.tell()==0
        checks+=['raw alias','truncated input']
        raw_paths=sorted((m.ROOT/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))
        assert len(raw_paths)==2
        for p in raw_paths:
            with p.open('rb') as f:
                offset,metadata=m.frame(f)
                assert metadata['width']==11656 and metadata['height']==8742 and offset==2318592
        checks.append('real 3FR metadata')
    print(checks)
if __name__=='__main__':run()
