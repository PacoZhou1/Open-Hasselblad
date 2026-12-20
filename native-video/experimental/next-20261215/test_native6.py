"""Run the standalone C binary on local 3FR layout + synthetic, known shifts."""
from simulate_six import *
import subprocess,time,os,hashlib
sys.path.insert(0,str(m.ROOT/'resources/toolchains/dng-validation-python'))
import rawpy
def run():
    originals=sorted((m.ROOT/'native-video/outputs/highres-source-20261011').glob('*/*.3FR'))
    assert len(originals)==2
    reference=OUT/'X2V_SIMULATED_Auto6_407MP.dng'
    assert reference.exists()
    exe=OUT/'auto6-host'
    report={'scope':'Host executable only, synthetic data with the source TIFF layout. Not a mechanical shift test.','checks':{}}
    report['binary']=hashlib.sha256(exe.read_bytes()).hexdigest()
    with tempfile.TemporaryDirectory()as td:
        d=Path(td);dest=d/'compare.dng'
        # Source header never leaves this temp directory. No original
        # photos, previews or maker data are copied into the delivered DNG.
        with originals[0].open('rb')as real:header=real.read(32768)
        paths=list(build_inputs(d,tile(),1))
        def test(order,ok,reason,output=dest,dry=False):
            t=time.monotonic()
            proc=subprocess.run([exe,'--check' if dry else '--test-fixture',output,*order],
                                timeout=70,capture_output=True,text=True)
            dur=time.monotonic()-t
            assert ok==(proc.returncode==0),(reason,proc.returncode,proc.stdout,proc.stderr)
            if not ok and reason!='existing':
                assert not output.exists()
            assert not list(d.glob('*.partial.*'))
            report['checks'][reason]=dict(rc=proc.returncode,elapsed_s=round(dur,4),
                    message=proc.stdout.strip().splitlines() if ok else proc.stderr.strip().split(' (')[0])
            print(reason,proc.returncode,round(dur,3),flush=True)
        for p in paths:
            with p.open('r+b')as f:
                f.write(header)
                f.truncate(32768+210510336)
        test([originals[0],originals[1]]*3,False,'real duplicate')
        test([paths[i]for i in (0,2,1,3,4,5)],False,'swapped')
        test(paths,True,'forward full')
        with rawpy.imread(str(dest))as native:
            assert native.raw_image_visible.shape==(17482,23310)
            assert native.white_level==64681
            assert ''.join(chr(native.color_desc[x]) for x in native.raw_pattern.ravel())=='GRBG'
            with tf.TiffFile(reference) as t:
                a=np.memmap(reference,dtype='<u2',offset=t.pages[0].dataoffsets[0],mode='r',shape=native.raw_image_visible.shape)
                assert np.array_equal(a,native.raw_image_visible)
                report['pixels_identical']=int(a.size)
        test(paths,False,'existing')
        dest.unlink()
        second=d/'python.dng'
        res=m.sources(paths,second)
        assert res['checks']['eligible']
        with rawpy.imread(str(second)) as original:
            assert np.array_equal(original.raw_image_visible,a)
        second.unlink()
        pixels=np.memmap(paths[4],dtype='<u2',mode='r+',offset=2318592,shape=(8742,11904))
        pixels[2600:2900,3300:3550]=63000
        pixels.flush();del pixels
        test(paths,False,'local motion')
        with paths[4].open('r+b')as f:f.truncate(50000)
        test(paths,False,'short write')
        for p in build_inputs_alt(d,tile(),-1,header):pass
        test(paths,True,'negative X check',dry=True)
        # A path replacement does not change bytes seen through the old
        # descriptor. The group must still be rejected before publication.
        with subprocess.Popen([exe,'--test-fixture',dest,*paths],stdout=subprocess.PIPE,
                              stderr=subprocess.PIPE,text=True) as process:
            limit=time.monotonic()+8
            while not list(d.glob('compare.dng.partial.*')):
                assert time.monotonic()<limit and process.poll() is None
                time.sleep(.005)
            paths[3].rename(d/'displaced')
            paths[3].write_bytes(b'replaced')
            _,err=process.communicate(timeout=15)
            assert process.returncode!=0 and 'source changed' in err
            assert not dest.exists() and not list(d.glob('*.partial.*'))
            assert paths[3].read_bytes()==b'replaced'
            report['checks']['source replaced during merge']=dict(rc=process.returncode)
            paths[3].unlink()
            (d/'displaced').rename(paths[3])
        test(paths,True,'reverse full')
        with rawpy.imread(str(dest))as rev:
            data=rev.raw_image_visible
            src=tile()
            # Negative X preserves the common field starting at (+1,+1).
            rows,cols=data.shape
            x=(np.arange(cols)+2)%2048
            for y in range(0,rows,64):
                block=data[y:y+64]
                for k in (0,1):
                    ix=(np.arange(y+k,y+len(block),2)+2)%2048
                    assert np.array_equal(block[k::2,k::2],src[ix[:,None],x[k::2],1])
            report['negative_green']=int(data.size//2)
    print(report,flush=True)
    (OUT/'native-report.json').write_text(json.dumps(report,indent=2)+'\n')

def build_inputs_alt(d,src,dx,header):
    for p in d.glob('frame-*.bin'):p.unlink()
    for p in build_inputs(d,src,dx):
        with p.open('r+b')as f:
            f.write(header)
            f.truncate(32768+210510336)
        yield p
if __name__=='__main__':run()
