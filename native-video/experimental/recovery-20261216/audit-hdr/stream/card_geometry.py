"""Full native projection for saved RGBA grabToImage cards. Offline analysis only."""
import argparse
import json
from pathlib import Path
import numpy as np
from compare_card import rgb,DEFAULT,SRC,OUTPUT,read_luts,lookup,ref,sha,describe


def bilinear(image,x,y):
    x=np.clip(x,0,image.shape[1]-1)
    y=np.clip(y,0,image.shape[0]-1)
    x0=x.astype(int);x1=np.minimum(x0+1,image.shape[1]-1)
    y0=y.astype(int);y1=np.minimum(y0+1,image.shape[0]-1)
    dx=(x-x0)[...,None];dy=(y-y0)[...,None]
    row=lambda j: image[j,x0]*(1-dx)+image[j,x1]*dx
    return (row(y0)*(1-dy)+row(y1)*dy)/255


def project(card,base,gain,h,table):
    actual,alpha=rgb(card)
    baseimg,_=rgb(base)
    gainimg,_=rgb(gain)
    ah,aw=actual.shape[:2];bh,bw=baseimg.shape[:2]
    assert baseimg.shape==gainimg.shape and (bw,bh)==(972,728)
    scale=min(aw/bw,ah/bh)
    # QQuickAnchors.alignWhenCentered snaps the origin, not the painted size.
    left,top=[int(np.floor(p+.5))for p in((aw-bw*scale)/2,(ah-bh*scale)/2)]
    expected=np.zeros_like(actual,dtype=np.float32)
    levels=np.zeros((ah,aw),dtype=np.float32)
    rect=np.zeros((ah,aw),dtype=bool)
    for row in range(0,ah,48):
        yy,xx=np.mgrid[row:min(row+48,ah),:aw]
        x=(xx+.5-left)/scale-.5
        y=(yy+.5-top)/scale-.5
        keep=(x>=-.5)&(x<bw-.5)&(y>=-.5)&(y<bh-.5)
        dst=(yy[keep],xx[keep])
        xy=(x[keep],y[keep])
        b,g=bilinear(baseimg,*xy),bilinear(gainimg,*xy)
        expected[dst]=lookup(ref(b,g,h),table)*255
        levels[dst]=g.max(-1)
        rect[dst]=True
    d=abs(expected[rect]-actual[rect])
    rounded=abs(np.rint(expected[rect])-actual[rect])
    hi=levels[rect]>.125
    result=dict(card=card.name,base=base.name,gain=gain.name,
        sha256={f.name:sha(f) for f in (card,base,gain)},headroom=h,origin=[left,top],
        painted=[bw*scale,bh*scale],pixels=int(rect.sum()),alpha_mismatches=(
            None if alpha is None else int((alpha!=rect.astype('u1')*255).sum())),
        all_abs=describe(d),high_abs=describe(d[hi]),
        rounded_equal_pct=round(float((rounded==0).mean()*100),4),
        rounded_max=int(rounded.max()),over_one_count=int((rounded>1).sum()))
    return result,(expected[rect],actual[rect].astype('f4'),levels[rect])


def delta(on,off):
    pred,obs,signal=on
    pred0,obs0,s0=off
    assert not np.any(s0)
    luma=np.array([.2126,.7152,.0722])
    predicted=((pred-pred0)*luma).sum(axis=-1)
    measured=((obs-obs0)*luma).sum(axis=-1)
    assert np.isfinite(predicted).all() and np.isfinite(measured).all()
    high=signal>.125
    return dict(high_count=int(high.sum()),changed_pixels=int(np.any(obs!=obs0,axis=1).sum()),
        high_mean_p95_max=describe(measured[high]),positive_high_pct=float((measured[high]>0).mean()*100),
        zero_gain_abs=describe(abs(obs[signal==0]-obs0[signal==0])),
        corr=round(float(np.corrcoef(predicted,measured)[0,1]),7),
        residual=describe(abs(predicted-measured)))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--folder',type=Path,default=DEFAULT)
    p.add_argument('--source',type=Path,default=SRC)
    p.add_argument('--h',type=float,default=2.9565000534)
    p.add_argument('--lut',type=int,default=180)
    p.add_argument('--card',type=int,nargs=2,action='append',metavar=('CARD','SOURCE'))
    p.add_argument('--out',default='card-geometric')
    args=p.parse_args()
    assert 0<args.h<8 and args.out.replace('-','').isalnum()
    cubes,meta=read_luts()
    levels=meta['mp_pb_hdr']['levels']
    lut=cubes['mp_pb_hdr'][levels.index(args.lut)]
    results=dict(scope='All painted pixels in saved 8-bit RGBA item outputs. Does not measure window depth, panel luminance or physical display.',
                 lut=args.lut,lut_sha256=meta['mp_pb_hdr']['sha256'],cards=[])
    images={}
    for num,src in (args.card or [(8,8),(18,8),(1,1),(5,5)]):
        zero=args.card is None and num==18
        card=args.folder/f'card-{num}.png'
        base=args.source/f'base-{src}.ppm'
        gain=args.folder/'gain-18.ppm' if zero else args.source/f'gain-{src}.ppm'
        r,data=project(card,base,gain,args.h,lut)
        if num in (8,18):images[num]=data
        results['cards'].append(r)
        print(card.name,r['pixels'],r['all_abs'],r['rounded_max'],r['alpha_mismatches'])
    if not args.card:
        results['pair']=delta(images[8],images[18])
        results['pair']['assumption']='card-18 base is card-8 per capture plan, not independently archived'
        print(results['pair'])
    OUTPUT.mkdir(parents=True,exist_ok=True)
    (OUTPUT/(args.out+'.json')).write_text(json.dumps(results,indent=2)+'\n')
