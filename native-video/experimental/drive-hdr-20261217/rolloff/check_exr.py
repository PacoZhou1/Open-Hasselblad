"""Local evidence for the full-resolution and phase-proxy EXR routes."""
import json
import tempfile
from pathlib import Path
from fractions import Fraction
import cv2
import numpy as np
from host import AFTERNOON, HERE, OUT, W, H, Host, read_frames, sha
from exr import full,write_frame
from curves import pb


def main():
    lib=Host(full=True)
    color=np.tile(np.array([[62001,33001],[33001,5107]],dtype='u2'),(25,25))
    fixture=cv2.demosaicing(color,cv2.COLOR_BayerRGGB2RGB_EA)
    assert np.all(fixture==[62001,33001,5107])
    source=AFTERNOON/'174240/fullspeed.mov'
    result=dict(scope='Frame 149. Temporary full-raster ZIP16 EXR, exact float readback. '
         'OpenCV EA demosaic, not a reference RAW converter.',cv=cv2.__version__,
         testEA=fixture[0,0].tolist(),harness=sha(HERE/'check_exr.py'),exrTool=sha(HERE/'exr.py'),
         green=sha(HERE/'x2v_green.h'),fullCode=sha(HERE/'full.c'))
    with tempfile.TemporaryDirectory(dir=OUT) as d:
        tmp=Path(d)
        for index,raw,m in read_frames(source,count=1,archive=True):
            assert index==149
            src=raw.copy()
            full_on,n,touched=full(lib,raw,m,True)
            full_off,n2,touched2=full(lib,raw,m,False)
            assert np.array_equal(src,raw) and n==n2==touched2==0
            # Independent 3x3 check: never touch fully safe neighborhoods;
            # all nine near-top samples require a neutral display proxy.
            safe=cv2.dilate(src,np.ones((3,3),'u1'))<256+.98*65279
            top=cv2.erode(src,np.ones((3,3),'u1'))>=65408
            safe[[0,-1],:]=False;safe[:,[0,-1]]=False
            top[[0,-1],:]=False;top[:,[0,-1]]=False
            delta=(full_on!=full_off).any(-1)
            assert not (safe&delta).any() and top.any() and (np.ptp(full_on[top],axis=1)==0).all()
            assert np.allclose(full_on.max(-1),full_off.max(-1),rtol=2e-7,atol=0)
            result.update(frame=index,dpc=n,nearTopGuard=touched,fullSafeCount=int(safe.sum()),
                          fullSafeChanged=int((safe&delta).sum()),fullTopCount=int(top.sum()),
                          fullTopMedianRGBBefore=np.median(full_off[top],axis=0).tolist(),
                          fullTopMedianRGBAfter=np.median(full_on[top],axis=0).tolist())
            del full_off
            result['full']=write_frame(tmp/'full.exr',full_on,Fraction(30))
            daylight,n3,nchanged=full(lib,raw,m,2)
            equal=(daylight==full_on).all(-1)
            assert n3==n and equal[safe].all() and equal[top].all() and (~equal).any()
            result['fullDaylight']=write_frame(tmp/'daylight.exr',daylight,Fraction(30))
            result['fullDaylight'].update(changed=int((~equal).sum()),guarded=nchanged,
                                         safeAndAllTopEqual=True)
            del daylight
            del full_on
            proxy,flags,_=lib.scene(raw,m,2)
            result['half']=write_frame(tmp/'half.exr',proxy,Fraction(30))
            result['halfGuarded']=int(((flags&4)>0).sum())
            # Match the independently reconstructed old player reference.
            p3,rgb,q=pb.scene_values(raw,m)
            reference,fade=pb.guard(p3,rgb,q)
            proxy,flags,_=lib.scene(raw,m,4)
            e=np.max(abs(proxy-reference),axis=-1)
            result['quarterVsIndependentP3MaxError']=float(e.max())
            assert np.all((fade>0)==((flags&4)>0)) and e.max()<1e-5
            entry=json.loads((OUT/'EXR-Lake149/sequence.json').read_text())['frames'][0]
            assert entry['sha256']==sha(OUT/'EXR-Lake149'/entry['file'])
            assert write_frame(tmp/'quarter.exr',proxy,Fraction(30))['sha256']==entry['sha256']
            result['quarter']=entry
    (OUT/'exr.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n')
    print(result)


if __name__=='__main__':
    main()
