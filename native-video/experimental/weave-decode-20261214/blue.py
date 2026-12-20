"""Offline C24/C25 only: preserve all real greens; update missing B values only.
Input: Bayer RGGB, first local row phase 0 mod 6.
"""
from pathlib import Path
import cv2,json,numpy as np
from recover import chroma,encode,rms
from audit import XYZ,dh,mhc,save,HERE,D
from colour_guard import holdouts
import subprocess
FOLDER=HERE.parents[2]/'local-verification/false-colour-20261110'
def blue(raw,variant):
    rows=np.arange(5,len(raw)-4,6)
    z=raw.astype('f4')-256.
    def blur(a):return cv2.GaussianBlur(a,(9,1),2.5)
    def clip(x):return np.clip(x,0,1)
    def green(y):
        p=z[y]
        return .5*(p[:,::2]+np.roll(p[:,::2],-1,axis=1))
    b0,b1=[z[rows+d,1::2] for d in (-2,2)]
    g0,g1=[green(rows+d) for d in (-2,2)]
    bv=(b0+b1)*.5;gv=(g0+g1)*.5
    m=bv.copy()
    if variant!='old':
        gm=green(rows)
        a=blur(bv);u=blur(gv)
        vv=np.maximum(blur((g0*g0+g1*g1)*.5)-u*u,0)
        vb=np.maximum(blur((b0*b0+b1*b1)*.5)-a*a,0)
        cov=blur((b0*g0+b1*g1)*.5)-u*a
        slope=np.clip((a+32.)/np.maximum(u+32,32),0,1.6)
        w=clip((cov/np.sqrt((vv+4096)*(vb+4096))-.75)/.2)
        ratio=(cov/(vv+4096)+.015)/(slope+.015)
        w*=clip((ratio-.4)*3)*clip((1.8-ratio)*2)
        w*=clip((np.minimum(u,a)-96)/256)
        w=blur(clip((w-.3)/.7))
        w=clip((w-.45)/.55)
        lo=cv2.erode(np.minimum(b0,b1),np.ones((1,5),np.uint8))
        hi=cv2.dilate(np.maximum(b0,b1),np.ones((1,5),np.uint8))
        m=np.clip(bv+w*slope*(gm-gv),lo,hi)
    out=raw.copy()
    out[rows,33:-32:2]=np.clip(np.floor(m[:,16:-16]+256.5),0,65535).astype('u2')
    return out

def counterchecks():
    values={}
    for name,c in holdouts():
        raw=c['raw'];skip=raw.copy()
        idx=np.arange(5,len(raw)-4,6)
        sl=(idx,slice(39,-38,2))
        skip[sl]=0
        vals=values.setdefault(name,[])
        score=[]
        for kind in ['old','new']:
            revised=blue(skip,kind)
            clean=revised.copy()
            clean[idx,33:-32:2]=raw[idx,33:-32:2]
            assert np.array_equal(clean,raw)
            score.append(rms(revised[sl].astype('f4')-raw[sl]))
        vals.append(score)
    return {k:np.median(v,0).round(3).tolist() for k,v in values.items()}

def tooth():
    m=json.loads((FOLDER/'input.json').read_text())
    raw=np.fromfile(FOLDER/'frame0-linear.u16','<u2').reshape(2912,3888)
    patch=raw[1176:1746,1866:2494]
    return [score(blue(patch,w),m)[0] for w in ['old','new']]

def score(raw,meta):
    a=np.maximum(0.,(raw.astype('f4')-256.)/65279.)
    a[::2,::2]*=meta['wb'][0];a[1::2,1::2]*=meta['wb'][2]
    rgb=encode(cv2.transform(mhc(a),XYZ @ np.array(meta['matrix'],'f4')))[24:544,54:574]
    y,c=chroma(rgb)
    mask=np.zeros(y.shape,'u1')
    cv2.fillPoly(mask,[np.int32([[126,151],[171,127],[156,230],[151,338],[194,425],[160,447],[132,365],[114,250]])],1)
    return [rms((c-cv2.GaussianBlur(c,(0,0),2))[mask>0]),rms((y-cv2.GaussianBlur(y,(0,0),2))[mask>0])],rgb

def sequence():
    m=json.loads((FOLDER/'input.json').read_text())
    file=Path(m['source'])
    assert file.name=='X2V_PRR_20261110_133304.mov' and m['frames']==249 and m['fps']==24
    metrics=[];temp=[];prev=None
    # Frame-relative affine motion estimated once from identical green samples.
    # Same transform and 12-px interior for every reconstruction, no history.
    cmd=[dh.DEC,'-v','error','-xerror','-i',file,'-frames:v','249','-pix_fmt','bayer_rggb16le','-f','rawvideo','-y','/dev/fd/1']
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as p:
        for i in range(249):
            buf=p.stdout.read(3888*2912*2)
            patch=np.frombuffer(buf,'<u2').reshape(2912,3888)[1176:1746,1866:2494].copy()
            if i==0:
                ref=np.fromfile(FOLDER/'frame0-linear.u16','<u2').reshape(2912,3888)
                assert np.array_equal(ref[1176:1746,1866:2494],patch)
            changed=blue(patch,'new')
            grid=np.zeros(patch.shape,bool)
            grid[5:-4:6,33:-32:2]=True
            assert np.array_equal(changed[~grid],patch[~grid])
            frames=[patch,blue(patch,'old'),changed]
            pairs=[];row=[]
            for label,arr in zip(['original','old','new'],frames):
                item,img=score(arr,m)
                if i==0:save('teeth-'+label,img)
                row.append(item)
                pairs.append(chroma(img)[1])
            metrics.append(row)
            gm=patch.astype('f4')/65535
            g=(gm[24:544:2,55:574:2]+gm[25:544:2,54:574:2])*.5
            if prev is not None:
                try:
                    cc,A=cv2.findTransformECC(prev[0],g,np.eye(2,3,dtype='f4'),cv2.MOTION_AFFINE,
                        (cv2.TERM_CRITERIA_COUNT|cv2.TERM_CRITERIA_EPS,30,1e-5),None,5)
                    if cc>.9:
                        A[:,2]*=2
                        line=[]
                        for one,before in zip(pairs,prev[1]):
                            err=cv2.warpAffine(one,A,(520,520),flags=cv2.INTER_LINEAR|cv2.WARP_INVERSE_MAP)-before
                            line.append(rms(err[12:-12,12:-12]))
                        temp.append(line)
                except cv2.error:pass
            prev=(g,pairs)
            if i%70==0:print(i,'/249',flush=True)
        assert p.wait()==0
    assert len(temp)>150
    v=np.asarray(metrics);delta=np.asarray(temp)
    results=dict(order=['original','replay_old','blue_only'],frames=len(metrics),
        temporal_pairs=len(temp),med_chroma_luma=np.median(v,0).round(3).tolist(),
        temporal_mean=delta.mean(0).round(3).tolist(),temporal_p95=np.percentile(delta,95,axis=0).round(3).tolist(),
        better_chroma_frames=int(np.sum(v[:,2,0]<v[:,1,0])),bayer_equal_outside_missing_blue=True)
    return results

if __name__=='__main__':
    result=sequence()
    result['masked_blue_rmse']=counterchecks()
    (D/'blue.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result)
