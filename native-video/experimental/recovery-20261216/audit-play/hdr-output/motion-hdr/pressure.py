"""CPU-only paired replay of 4 x 90 checked consecutive local frames."""
import ctypes as C,subprocess,json,sys,hashlib,struct,os
from pathlib import Path
import numpy as np
from motion import HERE,LOCAL,OUT,STAGE,stage,sha
os.environ.update(TMPDIR=str(OUT),CLANG_MODULE_CACHE_PATH=str(OUT/'modules'))
sys.path.insert(0,str(HERE.parents[2]/'audit-hdr'))
import photo_bridge as pb
SOURCES=LOCAL/'recovery-20261216/afternoon'
NAMES=('174240','172827','144643','145619')
W=3888;H=2912
def sample(b,i):
    c=b.rindex(b'co64');s=b.rindex(b'stsz')
    n=struct.unpack_from('>I',b,c+8)[0]
    assert 0<=i<n and struct.unpack_from('>II',b,s+8)==(0,n)
    return [struct.unpack_from('>Q',b,c+12+8*i)[0],struct.unpack_from('>I',b,s+16+4*i)[0]]

def sequence(name):
    d=SOURCES/name
    j=json.loads((d/'fullspeed.json').read_text())
    ids=j['indices']
    assert j['source']=='X2V_PRR_20261216_'+name and j['fps']==30 and ids==list(range(ids[0],ids[0]+90))
    f=d/'fullspeed.mov';data=f.read_bytes();orig=(d/'tail').read_bytes()
    params=[]
    for k,i in enumerate(ids):
        assert sample(orig,i)==j['loc'][k]
        start,n=sample(data,k)
        b=data[start:start+n]
        assert n==j['loc'][k][1] and hashlib.sha256(b).hexdigest()==j['sha256'][k]
        assert b[4:8]==b'prrf' and struct.unpack_from('>HH',b,16)==(W,H)
        assert b[20:28]==bytes(6)+b'\xfe\xff'
        params.append(np.array(struct.unpack_from('>12f',b,28),'f4'))
    del data
    cmd=[pb.DEC,'-v','error','-xerror','-threads','4','-i',f,'-frames:v','90',
         '-fps_mode','passthrough','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE)as dec:
        try:
            for k,i in enumerate(ids):
                buf=dec.stdout.read(W*H*2)
                assert len(buf)==W*H*2
                a=np.frombuffer(buf,'<u2').reshape(H,W)
                yield k,i,a,params[k]
            assert not dec.stdout.read(1) and dec.wait(timeout=20)==0
        finally:
            if dec.poll() is None:dec.kill()

def reference(lib,raw,p,base,gain,repairs):
    corrected=raw.copy()
    assert lib.repair(corrected.ctypes.data)==repairs
    p3,r709,q=pb.scene_values(corrected,p)
    protected,fade=pb.guard(p3,r709,q)
    x=protected.reshape(364,2,486,2,3).mean(axis=(1,3))
    b,g,_=pb.encode(x)
    def error(a,c):
        delta=np.abs(np.rint(a*255).astype('i4')-c)
        return int(delta.max())
    eb=error(b,base);eg=error(g,gain)
    assert eb<=1 and eg<=1,(eb,eg)
    ref=pb.direct_code(x,3.)
    delivered=pb.ref(base.astype('f4')/255,gain.astype('f4')/255,3.)
    e=np.max(abs(delivered-ref),axis=-1)*1023
    return dict(base_max=eb,gain_max=eg,hlg_p99=round(float(np.percentile(e,99)),4),
                hlg_max=round(float(e.max()),4),guarded=int((fade>0).sum()))

def create_lib():
    stage()
    s=(STAGE/'prr_play.c').read_text()
    r=s[s.index('struct render_job {'):s.index('static void *read_fn')]
    src=OUT/'draw.c';src.write_text((HERE/'draw_test.c').read_text().replace('/* @workers@ */',r))
    lib=OUT/'draw.dylib'
    subprocess.run(['clang','-std=c11','-D_DARWIN_C_SOURCE','-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA',
        '-O2','-Wall','-Wextra','-Werror','-I',STAGE,'-dynamiclib',src,
        STAGE/'prr_view.c',STAGE/'oem_spotmap.c','-o',lib],check=True)
    f=C.CDLL(str(lib))
    f.start.argtypes=[C.c_void_p,C.c_int];f.start.restype=None
    f.draw.argtypes=[C.c_void_p]*5+[C.c_int,C.c_void_p];f.draw.restype=C.c_uint
    f.stop.argtypes=[];f.stop.restype=None
    f.repair.argtypes=[C.c_void_p];f.repair.restype=C.c_int
    sites=np.array(sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0])),'u4')
    assert len(sites)==5091
    f.start(sites.ctypes.data,len(sites))
    return f

def measure():
    lib=create_lib()
    frames=[]
    digest=lambda b:hashlib.sha256(b).hexdigest()
    rgb,base,gain=[np.empty((364,486,3),'u1')for _ in range(3)]
    t=np.empty(4,'u8')
    raster=np.zeros((2912,3968),'<u2')
    fixture=OUT/'pairs-final';fixture.mkdir(exist_ok=True)
    for name in NAMES:
        for k,i,raw,p in sequence(name):
            raster[:,:3888]=raw
            rep=lib.draw(raster.ctypes.data,p.ctypes.data,rgb.ctypes.data,base.ctypes.data,
                         gain.ctypes.data,k%2,t.ctypes.data)
            assert (gain==gain[...,0:1]).all()
            row=dict(clip=name,index=i,seq=k,repairs=rep,
                     times_us=(t/1000).round(4).tolist(),sdr=digest(rgb),base=digest(base),gain=digest(gain))
            if k in (0,22,45,67,89):
                row['quality']=reference(lib,raw,p,base,gain,rep)
            frames.append(row)
            if name=='174240' and k<16:
                for tag,image in [('base',base),('gain',gain)]:
                    (fixture/f'{tag}-{k+1}.ppm').write_bytes(b'P6\n486 364\n255\n'+image.tobytes())
            if k%30==0:print(name,k,i,rep,row.get('quality',''),flush=True)
        assert k==89
    lib.stop()
    assert len(frames)==360
    results=dict(scope='Host ARM64: predecoded Bayer, B5 DPC, C6 SDR equality, three workers. No device FPS.',
        timing='Microseconds [C6 wall, dual wall, C6 CPU, dual CPU], balanced first order.',
        impl=sha(STAGE/'prr_view.c'),clips={},frames=frames)
    for name in [*NAMES,'all']:
        entries=[r for r in frames if name=='all' or r['clip']==name]
        a=np.array([r['times_us'] for r in entries])
        results['clips'][name]=dict(count=len(entries),surviving_pairs=len(set((r['base'],r['gain'])for r in entries)),
            p50=np.median(a,axis=0).round(3).tolist(),p95=np.percentile(a,95,axis=0).round(3).tolist(),
            repairs=sum(r['repairs']for r in entries))
    (OUT/'pressure.json').write_text(json.dumps(results,indent=2)+'\n')
    print(results['clips'])
if __name__=='__main__':measure()
