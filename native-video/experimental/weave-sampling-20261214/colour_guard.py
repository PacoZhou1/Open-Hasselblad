"""Holdouts for a missing-row repair; real colours and isoluminant adversaries.

Call holdouts() to test another reconstruction. The raw arrays contain the true
row. Do not let any estimator see sites on y % 6 == 5. All arrays are RGGB.
"""
import json
import numpy as np
import cv2
import tifffile
from PIL import Image
from forward import (PHOTO,HERE,GAIN,OUT,H,W,MARGIN,CAM,source,cases,
                     chroma,green_guide,encode)


def scenes():
    # Camera JPEG: previously unused shelf with red, green and yellow packaging.
    # The crop is native, not a screenshot of the comparison sheet.
    scene,_=source()
    yield 'weave',scene
    with Image.open(PHOTO) as im:
        a=np.array(im.crop((24,2700,24+3*(W+2*MARGIN),2700+3*(H+2*MARGIN))),np.float32)/255.
        yield 'shelf',GAIN*np.where(a<=.04045,a/12.92,((a+.055)/1.055)**2.4)
    y,x=np.indices(scene.shape[:2],dtype='f4')/3.
    # Constant linear Y, red/green and blue/yellow changes at representable
    # vertical frequencies. G may fail to predict B, or anticorrelate with it.
    for label,v in [('red_green',[.155,-.155*.2126/.7152,0.]),
                    ('blue_yellow',[-.025,-.025,.025*(1-.0722)/.0722])]:
        base=.36 if label=='blue_yellow' else .2
        for f in (.08,.18):
            wave=np.sin(2*np.pi*(f*y+.04*x))
            yield f'{label}_{f}',base+wave[:,:,None]*np.array(v,np.float32)
    yield 'independent_rgb',np.stack([.2+.12*np.sin(2*np.pi*(.14*x+.11*y)),
                                     .2+.11*np.cos(2*np.pi*(.09*x-.13*y)),
                                     .2+.11*np.sin(2*np.pi*(.12*x+.16*y))],-1)


def still_raw():
    # Different date/subject. Test masked-site prediction against the actual
    # Bayer values. No co-sited RGB truth is available for a physical RAW.
    f=HERE.parent/'dng/evidence/real-still-3648/B0003648-raw-preserved-final.dng'
    with tifffile.TiffFile(f) as t:
        pg=t.pages[0]
        assert pg.shape==(8842,11904) and pg.tags[33422].value==bytes([0,1,1,2])
        assert pg.tags[50714].value==(4096,1) and pg.tags[50717].value==64681
    a=tifffile.memmap(f,mode='r')
    for label,y0,x0 in [('dark_blinds',1380,1300),('blue_light',4950,8750)]:
        for phase in range(6):
            y=y0+6*phase
            def get(d):
                return a[y:y+3*324:3,x0+d:x0+d+3*372:3].astype('f4')
            s=(get(-2)+2*get(0)+get(2))*.25
            raw=np.rint(np.clip(256.+(s-4096.)*65279./(64681.-4096.),0.,65535.)).astype('u2')
            yield 'raw_'+label,dict(raw=raw,truth=None,roi=(slice(6,-6),slice(6,-6)))


def holdouts():
    for name,scene in scenes():
        for case in cases(scene,rggb=True):
            yield name,case
    yield from still_raw()


def mean_row(raw):
    v=raw.copy()
    r=np.arange(5,len(v)-2,6)
    v[r]=(raw[r-2].astype('i4')+raw[r+2].astype('i4')+1)//2
    return v


def evaluate(c,est):
    """Compute errors on withheld row, not on an array dominated by healthy sites."""
    raw,roi=c['raw'],c['roi']
    # Copy because a caller may operate in place.
    damaged=raw.copy()
    damaged[5::6]=0
    v=est(damaged)
    assert v.shape==raw.shape and v.dtype==raw.dtype
    ok=np.arange(len(raw))%6!=5
    assert np.array_equal(v[ok],raw[ok])
    delta=(v[roi].astype('f4')-raw[roi])[5::6]
    scores={'G_rmse':float(np.sqrt(np.mean(delta[:,::2]**2))),
            'B_rmse':float(np.sqrt(np.mean(delta[:,1::2]**2)))}
    if c['truth'] is not None:
        dem=cv2.cvtColor(v,cv2.COLOR_BayerRGGB2RGB_EA)
        rgb=encode(cv2.transform((dem.astype('f4')-256.)/65279.,CAM))
        y,cc=chroma(rgb[roi])
        yt,ct=chroma(c['truth'][roi])
        scores.update(Y_mae=float(np.mean(np.abs(y-yt))),C_rms=float(np.sqrt(np.mean((cc-ct)**2))))
        # Projection onto the known colour detail: simply desaturating the
        # result may reduce RMS on weakly coloured material but loses gain.
        ref=ct-cv2.GaussianBlur(ct,(0,0),3.)
        test=cc-cv2.GaussianBlur(cc,(0,0),3.)
        scores['C_detail_gain']=float(np.sum(test*ref)/max(float(np.sum(ref*ref)),1e-8))
    return scores


def compare(methods):
    data={}
    for name,c in holdouts():
        for label,est in methods.items():
            result=evaluate(c,est)
            data.setdefault(name,{}).setdefault(label,[]).append(result)
    return {n:{k:{m:np.round(np.percentile([d[m] for d in rows],[0,50,100]),4).tolist()
              for m in rows[0]} for k,rows in tests.items()} for n,tests in data.items()}


if __name__=='__main__':
    report=compare({'row':mean_row,'guide':lambda raw:green_guide(raw,0,0)})
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'colour-guard.json').write_text(json.dumps(report,indent=2)+'\n')
    for name,p in report.items():
        print(name,{k:[round(v[k][1],2) for v in p.values()] for k in p['row']})
