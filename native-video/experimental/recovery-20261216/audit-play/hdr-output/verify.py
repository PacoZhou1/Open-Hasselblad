"""Validate C PPM/gain and actual packed RGB10_A2 through the local GL330 test."""
from samples import HERE,SRC,OUT,Renderer,take,reference,W,H,pb
from pathlib import Path
import json,hashlib,subprocess,struct,tempfile,sys
import numpy as np

def payload(raw,p,sites,cfa=0,span=65279,pad=0):
    assert raw.dtype==np.uint16 and raw.shape==(H,W)
    if pad:
        raw=np.pad(raw,((0,0),(0,pad)),constant_values=65535)
    return (struct.pack('<4I',len(sites),cfa,span,W+pad)+np.asarray(sites,'<u4').tobytes()
            +np.asarray(p,'<f4').tobytes()+raw.tobytes())

def send(dst,serial,index,buf,headroom='20000',san=False,bad=False):
    exe=OUT/('frame_san' if san else 'frame')
    proc=subprocess.run([exe,dst,str(serial),str(index),str(headroom)],input=buf,timeout=20)
    assert proc.returncode==(1 if bad else 0),proc.returncode
    if bad:return None
    raw=(dst/'ready.json').read_bytes()
    assert raw==(dst/f'ready-{serial}.json').read_bytes()
    j=json.loads(raw)
    assert (j['serial'],j['frameIndex'],j['width'],j['height'])==(serial,index,W//4,H//4)
    result={'info':j}
    for k in ['base','gain','sdr']:
        if not j[k]:continue
        assert j[k]==f'{k}-{serial}.ppm'
        packet=(dst/j[k]).read_bytes()
        hdr=b'P6\n972 728\n255\n'
        assert packet.startswith(hdr)
        result[k]=np.frombuffer(packet[len(hdr):],'u1').reshape(H//4,W//4,3)
    if j['hlg']:
        assert j['hlg']==f'hlg-{serial}.rgb10a2'
        word=np.fromfile(dst/j['hlg'],'<u4').reshape(H//4,W//4)
        assert (word>>30==3).all()
        result['word']=word
        result['hlg']=np.stack([(word>>s)&1023 for s in (0,10,20)],axis=2)
    return result

def err(a,b):
    d=np.abs(a.astype('i4')-b.astype('i4'))
    return dict(max=int(d.max()),different=int(np.count_nonzero(d)))

def compare(a,r,headroom):
    j=a['info']
    assert j['hdrReady'] and j['repairs']==r['n']
    assert np.array_equal(a['sdr'],r['sdr'])
    assert (a['gain']==a['gain'][...,0:1]).all()
    errors={k:err(a[k],r[k])for k in ('base','gain','sdr')}
    errors['hlg']=err(a['hlg'],np.rint(pb.direct_code(r['guarded'],headroom)*1023))
    assert max(v['max']for v in errors.values())<=1,errors
    return errors

def view(gl,luts,a,r):
    src=r['corrected'].reshape(H//4,4,W//4,4)
    safe=src.max(axis=(1,3)) < .98*65279+256
    clipped=src.min(axis=(1,3))>=65408
    bright=safe & (r['p3'].max(-1)>1) & (r['p3'].min(-1)>=0) & ~r['over']
    assert bright.any() and (r['fade'][safe]==0).all()
    assert a['info']['fullyClipped']==int(clipped.sum())
    assert (np.ptp(a['base'][clipped],axis=-1)<=1).all()
    base=a['base'].astype('f4')/255;gain=a['gain'].astype('f4')/255
    high=gl.run(base,gain,4.)
    restored=pb.unhlg(high[bright])*16
    original=pb.mul(r['guarded'][bright],pb.M)
    relative=np.abs(restored-original).max(-1)/original.max(-1)
    p99=float(np.percentile(relative,99)*100)
    assert p99<1.25,p99
    result={}
    target=pb.direct_code(r['guarded'],2.)
    for label in ('mp_pb_hdr','evf_pb_hdr'):
        lut=np.ascontiguousarray(luts[label][1],dtype='f4')
        ideal=gl.run(target,np.zeros_like(base),0,lut,0)
        paired=gl.run(base,gain,2.,lut,1)
        packed=np.empty_like(base)
        e=gl.r.render(W//4,H//4,a['word'].ctypes.data,gain.ctypes.data,lut.ctypes.data,
                      0.,4.,0,10,packed.ctypes.data)
        assert e==0 and np.isfinite(packed).all()
        result[label]=dict(pair=pb.quality(paired,ideal,bright),direct10=pb.quality(packed,ideal,bright))
        assert result[label]['direct10']['p99']<2 and result[label]['pair']['p99']<3
    oldwhite=safe & (r['r709'].min(-1)>1)
    return dict(real_above_white=int(bright.sum()),hard_white_with_reserve=int(oldwhite.sum()),
        distinct_green_10bit=int(np.unique(a['hlg'][...,1][oldwhite]).size),
        clipped=int(clipped.sum()),guard_touched_safe=int(np.count_nonzero(safe & (r['fade']>0))),
        paired_reconstruction_pct_p99=round(p99,4),after_lut_10bit=result)

def validation(r,dst):
    # Fixed, recorded-scale linear luminance. Do not normalize by scene peak.
    axes=np.linalg.inv(pb.TO_709)
    prm=np.array([1,1,*axes.ravel(),8],dtype='f4')
    y=np.rint(np.linspace(256,65535,W//4)).astype('<u2').repeat(4)
    raw=np.tile(y,(H,1))
    # Real body-local candidate sites, synthetic outliers, arbitrary padding.
    points=r.sites[::61]
    raw.flat[points]=65535
    buf=payload(raw,prm,r.sites,pad=80)
    a=send(dst,1,5,buf,san=True)
    ref=reference(r,raw,prm)
    assert ref['n']>0
    checked=compare(a,ref,2)
    before=(dst/'ready.json').read_bytes()
    for bad in (buf[:-4],payload(raw,prm,[10]),payload(raw,prm,[8000,8000])):
        send(dst,2,6,bad,san=True,bad=True)
    send(dst,1,1,buf,san=True,bad=True)
    (dst/'gain-2.ppm').write_bytes(b'occupied')
    send(dst,2,6,buf,san=True,bad=True)
    assert (dst/'gain-2.ppm').read_bytes()==b'occupied' and (dst/'ready.json').read_bytes()==before
    assert not (dst/'ready-2.json').exists()
    b=send(dst,3,5,buf,'40000',True)
    assert np.array_equal(a['sdr'],b['sdr']) and np.array_equal(a['gain'],b['gain'])
    assert np.array_equal(a['base'],b['base']) and not np.array_equal(a['word'],b['word'])
    c=send(dst,4,5,payload(raw,prm,r.sites,span=0),'20000',True)
    assert not c['info']['hdrReady'] and c['info']['base']==c['info']['gain']==c['info']['hlg']==''
    assert np.array_equal(c['sdr'],a['sdr'])
    d=send(dst,5,5,buf,'off',True)
    assert d['info']['hdrReady'] and not d['info']['hlg'] and np.array_equal(d['gain'],a['gain'])
    return dict(repairs=ref['n'],max_quantization_errors=checked,failed_packets_preserve_previous=True,
                invalid_metadata_sdr_only=True,paired_headroom_invariant=True,hlg_headroom_sensitive=True)

def main():
    report={'scope':'Host only; H=2 or 4 simulated, no device compositor or panel test.','frames':[]}
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        d=Path(tmp)
        r=Renderer(d,src=SRC)
        report['asan_ubsan']=validation(r,d)
        print('Synthetic, fallback, corrupt and stale publication checks passed',flush=True)
        luts,_=pb.read_luts()
        gl=pb.Host(d)
        report['gl']=gl.meta
        try:
            for serial,(i,raw,p) in enumerate(take('roomnew'),6):
                a=send(d,serial,i,payload(raw,p,r.sites,pad=80))
                ref=reference(r,raw,p)
                stats=dict(frameIndex=i,errors=compare(a,ref,2.),display=view(gl,luts,a,ref))
                report['frames'].append(stats)
                print(i,stats['display'],flush=True)
        finally:
            gl.r.finish()
    (OUT/'verify.json').write_text(json.dumps(report,indent=2)+'\n')

if __name__=='__main__':main()
