"""Host-only render of real motion PPM pairs and a matching paused frame."""
from pathlib import Path
import sys,json,tempfile,hashlib
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]/'panel'))
from test_pair_gpu import build,ROOT,QSB,read_luts,lookup,ref,shader,sha

E=ROOT/'local-verification/recovery-20261216'
OUT=E/'audit-hdr/stream/motion'
PRODUCER=E/'audit-play/hdr-output'
FRAMES=PRODUCER/'motion-hdr/pairs-final'


def read(folder,num,w,h):
    header=f'P6\n{w} {h}\n255\n'.encode()
    planes=[]
    for key in ('base','gain'):
        payload=(folder/f'{key}-{num}.ppm').read_bytes()
        assert payload.startswith(header)
        planes.append(np.frombuffer(payload[len(header):],dtype='u1').reshape(h,w,3))
    return planes


def stats(x):
    return {k:round(float(v),5) for k,v in dict(mean=x.mean(),mae=abs(x).mean(),
        p95_abs=np.percentile(abs(x),95),p99_abs=np.percentile(abs(x),99),max_abs=abs(x).max()).items()}


def compare(old,new,gain):
    diff=(new-old)*255.
    y=(diff*[.2126,.7152,.0722]).sum(-1)
    gt=gain[...,0]>255*.125
    report=dict(y_prime=stats(y),highlights=int(gt.sum()),chroma_range=stats(np.ptp(diff,axis=-1)))
    if gt.any():report['highlight_y_prime']=stats(y[gt])
    return report


def run(lib):
    H=2.9565000534057617
    tables,meta=read_luts()
    lut=tables['mp_pb_hdr'][meta['mp_pb_hdr']['levels'].index(180)]
    source=json.loads((FRAMES.parent/'pressure.json').read_text())
    reference=[r for r in source['frames'] if r['clip']=='174240' and r['seq']<16]
    assert [r['index'] for r in reference]==list(range(149,165))
    vertex=QSB.with_name('photo.vert.qsb')
    renderer=lib.start(shader(QSB,b'330'),shader(vertex,b'330'))
    assert renderer
    report=dict(scope='Desktop OEM GL330 on RGB10_A2. Truth: same RGB8 textures through independent software math. Not on-camera performance, panel luminance, or optical output.',
        shader=sha(QSB),vertex=sha(vertex),table=meta['mp_pb_hdr']['sha256'],level=180,headroom=H,
        renderer=renderer.decode(),motion=[],comparison='8-bit display-code units, same LUT held fixed; paused 2x2 output box-filtered to motion geometry')
    def render(a,g,h):
        out=np.zeros_like(a,dtype='f4')
        rc=lib.render(a.shape[1],a.shape[0],a.ctypes.data,g.ctypes.data,lut.ctypes.data,
                      h,4,1,8,out.ctypes.data)
        assert rc==0 and np.isfinite(out).all()
        code=out*1023
        assert abs(code-np.rint(code)).max()<.001
        error=code-lookup(ref(a/255,g/255,h),lut)*1023
        assert abs(error).max()<2,abs(error).max()
        return out,stats(error)
    try:
        for i,r in enumerate(reference,1):
            a,g=read(FRAMES,i,486,364)
            assert all(hashlib.sha256(x.tobytes()).hexdigest()==r[k] for x,k in zip((a,g),('base','gain')))
            now,err=render(a,g,H)
            report['motion'].append(dict(index=r['index'],errors10=err,base=r['base'],gain=r['gain']))
            if i==1:
                early,_=render(a,g,3.)
                report['headroom_only_3_to_stable']=compare(early,now,g)
                still=PRODUCER/'afternoon'
                assert json.loads((still/'ready-2.json').read_text())['frameIndex']==149
                b,j=read(still,2,972,728)
                full,_=render(b,j,H)
                blocks=full.reshape(364,2,486,2,3)
                paused=blocks.mean(axis=(1,3))
                smooth=(np.ptp(blocks,axis=(1,3)).max(-1)*255)<=8
                report['motion_to_pause']=compare(now,paused,g)
                report['smooth_input_pixels']=int(smooth.sum())
                report['smooth_motion_to_pause']=compare(now[smooth],paused[smooth],g[smooth])
    finally:lib.finish()
    return report


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        r=run(build(Path(tmp)))
    (OUT/'motions-gpu.json').write_text(json.dumps(r,indent=2)+'\n')
    print('worst 10bit error',max(x['errors10']['max_abs'] for x in r['motion']))
    print(r['headroom_only_3_to_stable'])
    print(r['motion_to_pause'])
    print(r['smooth_input_pixels'],r['smooth_motion_to_pause'])
