"""Independent clip test for optional green estimate at fixed H=2."""
import json
import tempfile
from pathlib import Path
import numpy as np
from film import CLIPS, encoder, verify_movie, yuv
from host import AFTERNOON, OUT, HERE, Host, read_frames, sha


def y10(rgb):
    return np.rint(64+876*np.einsum('...j,j->...',rgb,np.array([.2627,.678,.0593],'f4'))).astype('i2')


def pink(v):
    return (np.minimum(v[...,0],v[...,2])-v[...,1]) > .12*np.maximum.reduce(
        (v[...,0],v[...,1],v[...,2]))


def clip(lib,name,stream):
    counts=np.zeros(8,dtype='i8')
    steps=[]
    for j,(idx,raw,m) in enumerate(read_frames(AFTERNOON/name/'fullspeed.mov',archive=True)):
        old,flags,n=lib.scene(raw,m)
        new,after,n2=lib.scene(raw,m,4,2)
        same=(old==new).all(-1)
        safe=(flags&1)>0
        top=(flags&2)>0
        assert n==n2 and same[safe].all() and same[top].all()
        # Same pixels before/after; the mask never follows the correction.
        bright=np.maximum.reduce((old[...,0],old[...,1],old[...,2]))>.95
        a=pink(old)&bright
        b=pink(new)&bright
        counts+=[int(v.sum())for v in (safe,top,~same,bright,a,b,b&~a,(after&32)>0)]
        _,hlg=lib.dctls(new,2)
        _,before=lib.dctls(old,2)
        y=y10(hlg)
        stream.write(yuv(hlg,y))
        x=(y-y10(before))[8:-8,8:-8]
        if j:
            delta=x-prev
            steps.append([int(np.median(delta)),int(abs(delta).max()),float((abs(delta)>=24).mean()),
                          max(float((delta>=24).mean()),float((delta<=-24).mean()))])
        prev=x
    assert len(steps)==89
    return dict(counts=dict(zip(['safe','allNearTop','changed','fixedBrightMask','oldPink','newPink',
                                 'introducedPink','greenRaised'],counts.tolist())),unchangedSafeAndAllTop=True,
                pairs=len(steps),maxAbsMedian=int(np.max(np.abs(np.asarray(steps)[:,0]))),
                maxLocal=int(np.max(np.asarray(steps)[:,1])),maxArea24=float(np.max(np.asarray(steps)[:,2])),
                maxOneWayArea24=float(np.max(np.asarray(steps)[:,3])))


def main():
    lib=Host()
    result=dict(scope='Same P3 shoulder, day-green on vs off. Mask uses OLD P3 peak >0.95. Pink proxy: '
                      'min(R,B)-G > 0.12*peak in linear P3. Not a semantic detector. Temporal: C2 HLG Y '
                      'difference with and without estimate, successive step in 876 codes, borders omitted.',
                files={p.name:sha(p) for p in [HERE/n for n in ['x2v_green.h','x2v_rolloff.h','daylight.py',
                      'host.py','check.c','X2V_P3D65_to_HLG.dctl','film.py']]},clips={})
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        mov=Path(td)/'X2V-Daylight-HLG.mov'
        with encoder(mov) as proc:
            try:
                for name in CLIPS:
                    result['clips'][name]=clip(lib,name,proc.stdin)
                    print(name,result['clips'][name],flush=True)
                proc.stdin.close()
                if proc.wait(timeout=45):raise RuntimeError('HEVC')
            finally:
                if proc.poll() is None:proc.kill()
        result['output']=verify_movie(mov)
        mov.replace(OUT/mov.name)
    (OUT/'daylight.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(result['output'])


if __name__=='__main__':main()
