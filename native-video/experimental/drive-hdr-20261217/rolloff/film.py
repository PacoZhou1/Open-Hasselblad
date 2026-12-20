"""Rebuild one 12 s HLG screening, plus small aggregate loss/temporal receipts."""
import hashlib
import json
from pathlib import Path
import subprocess
import tempfile

import numpy as np
from host import AFTERNOON, DEC, HERE, OUT, SRC, Host, read_frames, sha
from curves import codes, f, old, pb

CLIPS = ('144643','174240','172827','145619')
H,W = 728,972


def yuv(rgb,y):
    r,g,b = np.moveaxis(rgb,-1,0)
    yf = .2627*r+.678*g+.0593*b
    def uv(diff,weight):
        a = diff/(2-2*weight)
        chroma = (a[::2,::2]+a[::2,1::2]+a[1::2,::2]+a[1::2,1::2])*.25
        return np.rint(512+896*chroma).astype('<u2').tobytes()
    return y.astype('<u2').tobytes()+uv(b-yf,.0593)+uv(r-yf,.2627)


def encoder(out):
    params = ('pools=4:frame-threads=2:log-level=error:colorprim=9:transfer=18:colormatrix=9:'
              'range=limited:chromaloc=1:repeat-headers=1:keyint=30:bframes=3')
    return subprocess.Popen(['ffmpeg','-v','error','-nostdin','-f','rawvideo','-pix_fmt','yuv420p10le',
        '-s',f'{W}x{H}','-r','30','-i','pipe:0','-an','-vf','setsar=1','-colorspace','bt2020nc',
        '-color_primaries','bt2020','-color_trc','arib-std-b67','-color_range','tv',
        '-chroma_sample_location','center','-c:v','libx265','-preset','fast','-crf','12',
        '-x265-params',params,'-tag:v','hvc1','-movflags','+faststart+write_colr',out],stdin=subprocess.PIPE)


def verify_movie(p):
    trace = subprocess.run(['ffmpeg','-v','trace','-i',p,'-c','copy','-frames:v','1',
                            '-bsf:v','trace_headers','-f','null','-'],check=True,stderr=subprocess.PIPE)
    for k,v in [('colour_primaries',9),('transfer_characteristics',18),('matrix_coefficients',9)]:
        rows=[s for s in trace.stderr.decode().splitlines() if 'trace_headers' in s and k in s]
        assert rows and all(row.rstrip().endswith('= '+str(v)) for row in rows)
    blob = p.read_bytes()
    marker = bytes.fromhex('00000012')+b'colrnclc'
    assert blob.count(marker)==1 and blob.index(b'hvcC')<blob.index(marker)<blob.index(b'mdat')
    offset = blob.index(marker)+len(marker)
    actual = blob[offset:offset+6]
    desired = bytes.fromhex('000900120009')
    if actual!=desired:
        assert actual==bytes.fromhex('000200020009')
        with p.open('r+b') as t:
            t.seek(offset)
            assert t.write(desired)==6
        assert p.read_bytes()==blob[:offset]+desired+blob[offset+6:]
    report = json.loads(subprocess.check_output(['ffprobe','-v','error','-count_frames','-show_entries',
        'stream=codec_tag_string,pix_fmt,width,height,nb_read_frames,avg_frame_rate,duration,color_space,'
        'color_transfer,color_primaries,color_range,chroma_location','-of','json',p]))['streams'][0]
    assert (report['nb_read_frames'],report['avg_frame_rate'],report['pix_fmt'],float(report['duration']))==(
            '360','30/1','yuv420p10le',12)
    assert [report[k] for k in ['color_primaries','color_transfer','color_space','color_range']]==[
            'bt2020','arib-std-b67','bt2020nc','tv']
    return dict(file=p.name,sha256=sha(p),**report)


def clip(lib,name,stream):
    source = AFTERNOON/name/'fullspeed.mov'
    meta,frames,repair = set(),[],0
    hist = np.zeros((3,1753),dtype='i8')
    steps = []
    lvl = np.zeros((4,1024),dtype='i8')
    counts = np.zeros(9,dtype='i8')
    maximum = 0.
    exposureLoss = []
    for j,(idx,raw,m) in enumerate(read_frames(source,archive=True)):
        x,flags,n = lib.scene(raw,m)
        peak=np.maximum.reduce((x[...,0],x[...,1],x[...,2]))
        low=np.minimum.reduce((x[...,0],x[...,1],x[...,2]))
        safe=(flags&1)>0
        top=(flags&2)>0
        fade=(flags&4)>0
        hi=safe&(peak>1)&(low>=0)
        assert not (safe&fade).any() and np.all(peak[top]==low[top])
        maximum=max(maximum,float(peak.max()))
        meta.add(hashlib.sha256(m).hexdigest())
        repair+=n
        frames.append(idx)
        hlg=np.empty_like(x)
        metrics=np.empty((H,W,4),'i2')
        lib.lib.screen(H*W,x.ctypes.data,hlg.ctypes.data,metrics.ctypes.data)
        y=metrics[...,0]
        assert y.min()>=64 and y.max()<=940 and np.isfinite(hlg).all()
        stream.write(yuv(hlg,y))
        # Same-frame new - old; differences of that difference over time.
        d=metrics[8:-8,8:-8,1:3].copy()
        if j:
            t=d-previous
            steps.append([[int(np.median(a)),int(abs(a).max()),int((abs(a)>=8).sum()),
                           int((abs(a)>=24).sum())] for a in np.moveaxis(t,-1,0)])
        previous=d
        for c in range(3):
            value=metrics[...,1+c][hi]
            hist[c]+=np.bincount(value+876,minlength=1753)
        z=peak[hi]
        a,b=old(z),f(z)
        vals=[codes(v**(1/2.2),bits) for bits in (255,1023) for v in (a,b)]
        for i,v in enumerate(vals):lvl[i]+=np.bincount(v,minlength=1024)
        counts+=[H*W,int(hi.sum()),int((safe&(low>1)).sum()),int(top.sum()),int(fade.sum()),
                 int((low<0).sum()),int((peak>12).sum()),int((vals[1]>=255).sum()),int((peak<=.5).sum())]
        if j in (0,44,89):
            exact,fast=lib.pairs(z)
            rgb=x[hi]
            base=codes((rgb*fast[:,0:1])**(1/2.2))/255
            gain=codes(fast[:,1:2])/255
            decoded=base**2.2*np.exp2(gain*4)
            err=np.max(abs(decoded-rgb),axis=1)/z
            linear,_=lib.dctls(rgb,4)
            assert np.array_equal(linear,rgb) and np.max(abs(exact-fast))<1e-5
            exposureLoss.append([idx,*np.percentile(err,[50,99,100]).tolist()])
    assert len(meta)==1 and len(frames)==90 and np.all(np.diff(frames)==1)
    def stats(h):
        assert h.sum()==counts[1]
        return dict(mean=float(h@(np.arange(len(h))-876)/h.sum()),
                    range=(np.flatnonzero(h)[[0,-1]]-876).tolist(),
                    p01p50p99=(np.searchsorted(h.cumsum(),np.array([.01,.5,.99])*h.sum())-876).tolist())
    def summary(a):
        return dict(pairs=len(a),maxAbsoluteGlobalMedian=int(abs(a[:,0]).max()),maxAbsoluteLocal=int(a[:,1].max()),
                    largestAreaAbove8=float(a[:,2].max()/((H-16)*(W-16))),
                    largestAreaAbove24=float(a[:,3].max()/((H-16)*(W-16))))
    return dict(first=frames[0],last=frames[-1],samples=len(frames),hashesChecked=len(frames),metadataSHA=meta.pop(),
        indexSHA=sha(source.with_suffix('.json')),tailSHA=sha(source.parent/'tail'),repairs=repair,maxPeak=maximum,
        counts=dict(zip(['all','safePositiveAbove1','safeAllChannelsAbove1','all16NearTop','fadeActive','negativeP3',
                         'fullHeadroomShoulder','safeNewSDRPeak255','underKnee'],counts.tolist())),
        uniqueSafePeakCodes=dict(zip(['old8','new8','old10','new10'],np.count_nonzero(lvl,axis=1).tolist())),
        hlgNarrow10=dict(zip(['directNewMinusOld','pairedNewMinusOld','newPairMinusDirect'],map(stats,hist))),
        temporal=dict(zip(['direct','paired'],map(summary,np.moveaxis(np.asarray(steps),1,0)))),
        fullHeadroomTransportErrorFrameMedianP99Max=exposureLoss)


def main():
    lib = Host(film=True)
    report = dict(scope='4x4 RGGB pause grid. H=2. Delta Y in 876 narrow-range HLG codes before HEVC. '
        'Temporal metric: successive change of new-minus-legacy, excluding 8px each edge. '
        'Safe: every source value < 256+0.98*65279. SafePositiveAbove1 also requires P3>=0 and peak>1. '
        'Full-headroom errors normalized by original P3 peak. No panel or sensor measurement.',
        sourceFiles={x.name:sha(x) for x in [DEC,HERE/'host.py',HERE/'screen.c',HERE/'check.c',
            HERE/'film.py',HERE/'x2v_rolloff.h',SRC/'oem_spotmap.c',SRC/'display_shoulder.h',*HERE.glob('*.dctl')]},
        clips={})
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        mov=Path(td)/'X2V-Rolloff-HLG.mov'
        with encoder(mov) as proc:
            try:
                for name in CLIPS:
                    result=report['clips'][name]=clip(lib,name,proc.stdin)
                    print(name,result['counts'],result['temporal'],flush=True)
                proc.stdin.close()
                if proc.wait(timeout=45):raise RuntimeError('x265')
            finally:
                if proc.poll() is None:proc.kill()
        report['output']=verify_movie(mov)
        mov.replace(OUT/mov.name)
    (OUT/'film.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n')
    print(report['output'])


if __name__=='__main__':
    main()
