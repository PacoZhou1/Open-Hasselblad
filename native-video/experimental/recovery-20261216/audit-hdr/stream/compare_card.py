"""Read existing same-context PNGs only; compare to OEM GPU math and controls."""
from pathlib import Path
import json
import argparse
import sys
import numpy as np
import cv2

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from photo_bridge import OUT as BASE,read_luts,lookup,ref,sha

SRC=BASE.parent/'audit-play/hdr-output/afternoon'
DEFAULT=BASE.parent/'20261216c1'
OUTPUT=BASE/'stream'


def rgb(path):
    data=cv2.imread(str(path),cv2.IMREAD_UNCHANGED)
    assert data is not None and data.dtype=='u1' and data.ndim==3 and data.shape[2]>=3
    return data[:,:,:3][:,:,::-1],data[:,:,3] if data.shape[2]==4 else None


def sample(source,x,y):
    # Match preserve-aspect-fit texture coordinates at destination pixel centres.
    return cv2.remap(source.astype('f4'),x.astype('f4'),y.astype('f4'),
                     cv2.INTER_LINEAR,borderMode=cv2.BORDER_REPLICATE)/255.


def describe(v):
    if not v.size:return None
    return dict(mean=round(float(v.mean()),4),p95=round(float(np.percentile(v,95)),4),
                max=round(float(v.max()),4))


def inputs(image,srcid,step=4):
    h,w=image.shape[:2]
    b,g,s=[rgb(SRC/f'{n}-{srcid}.ppm')[0] for n in ('base','gain','sdr')]
    assert b.shape==g.shape==s.shape==(728,972,3)
    yy,xx=np.mgrid[0:h:step,0:w:step]
    scale=min(w/972.,h/728.)
    u=(xx+.5-w/2.)/scale+485.5
    v=(yy+.5-h/2.)/scale+363.5
    mask=(u>1)&(u<970)&(v>1)&(v<726)
    xy=(yy[mask],xx[mask])
    planes=[sample(src,u,v)[mask]for src in (b,g,s)]
    return xy,planes


def compare(path,index,h):
    image,a=rgb(path)
    srcid=8 if index==18 else index
    xy,(base,gain,sdr)=inputs(image,srcid)
    actual=image[xy].astype('f4')
    hist={'mean_rgb':np.round(actual.mean(0),3).tolist(),
          'dynamic_codes':int(actual.max()-actual.min()),
          'transparent_pct':round(float((a[xy]<250).mean())*100,5) if a is not None else 0}
    highlights=gain.max(-1)>.125
    current=gain if index!=18 else np.zeros_like(gain)
    equations={'paired':ref(base,current,h),'zero':ref(base,np.zeros_like(gain),h),
               'rawP3':base,'rawSDR':sdr,'gainOnly':current}
    tables,meta=read_luts()
    groups=meta['mp_pb_hdr']['levels']
    options=[]
    def score(label,pred):
        err=abs(actual-pred*255.)
        options.append(dict(name=label,mean=round(float(err.mean()),5),
                            p95=round(float(np.percentile(err,95)),4),
                            highlights_mae=round(float(err[highlights].mean()),4) if highlights.any() else None))
    for k,v in equations.items():
        score(k,v)
        if k not in ('paired','zero','rawP3'):continue
        for i,level in enumerate(groups):
            score(k+'+hdr'+str(level),lookup(v,tables['mp_pb_hdr'][i]))
    for i,level in enumerate(groups):
        score('base+thumb'+str(level),lookup(base,tables['mp_pb_hdr_thumb'][i]))
        score('sdr+lut'+str(level),lookup(sdr,tables['mp_pb_sdr'][i]))
    options.sort(key=lambda v:v['mean'])
    return dict(index=index,source=srcid,sha256=sha(path),shape=list(image.shape),sampled=len(actual),
                headroom=h,highlights=int(highlights.sum()),**hist,ranked=options)


def pair(path,a,b,h):
    x,_=rgb(path/f'card-{a}.png')
    y,_=rgb(path/f'card-{b}.png')
    assert x.shape==y.shape
    xy,(base,gain,_)=inputs(x,a,2)
    table=read_luts()[0]['mp_pb_hdr'][1]
    pred=(lookup(ref(base,gain,h),table)-lookup(ref(base,np.zeros_like(gain),h),table))*255
    delta=x[xy].astype('f4')-y[xy]
    chroma=np.ptp(delta,axis=1)
    luma=(delta*np.array([.2126,.7152,.0722])).sum(-1)
    ypred=(pred*np.array([.2126,.7152,.0722])).sum(-1)
    signal=gain.max(-1)
    corr=float(np.corrcoef(luma,ypred)[0,1]) if luma.std()>0 and ypred.std()>0 else None
    return dict(sampled=len(delta),changed=int(np.any(delta!=0,axis=-1).sum()),
                vs_ref180_luma_corr=round(corr,6) if corr is not None else None,
                positive_high_pct=round(100*float((luma[signal>.125]>0).mean()),4),
                gain_gt125_luma=describe(luma[signal>.125]),zero_gain_max_abs=describe(abs(delta[signal==0])),
                delta_chroma=describe(chroma),delta_error_ref180=describe(abs(luma-ypred)))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--folder',type=Path,default=DEFAULT)
    parser.add_argument('--h',type=float,required=True)
    a=parser.parse_args()
    assert 0<a.h<8
    result=dict(scope='Saved RGBA/8-bit item readback only; one pixel per 4x4 block, central fit; not physical HBM, window depth or screen luminance.',
                cards=[])
    for idx in (8,18,1,5):
        p=a.folder/f'card-{idx}.png'
        if not p.is_file():continue
        d=compare(p,idx,a.h)
        print(idx,d['shape'],d['mean_rgb'],d['transparent_pct'],d['ranked'][:2],flush=True)
        result['cards'].append(d)
    if {8,18}<={v['index'] for v in result['cards']}:
        result['gain_ab']=pair(a.folder,8,18,a.h)
        print(result['gain_ab'])
    if result['cards']:
        OUTPUT.mkdir(parents=True,exist_ok=True)
        (OUTPUT/'card-readback.json').write_text(json.dumps(result,indent=2)+'\n')
