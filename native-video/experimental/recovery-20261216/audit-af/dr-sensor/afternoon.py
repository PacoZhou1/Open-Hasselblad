"""Three original frame samples per clip. No inter-frame exposure inference."""
import hashlib
import json
import struct
import sys

import numpy as np
from exposure import HERE,R,snapshot
sys.path.insert(0,str(HERE.parents[1]/'audit-hdr'))
from pause_check import frames
from photo_bridge import mul,TO_709,TO_P3

DATA=R/'afternoon'
NAMES={'132526':'窗边湖景','134915':'码头船只','144643':'木廊','145619':'湖畔草地',
       '151254':'羊','172827':'栈道','174240':'湖面逆光','174435':'岸边浪花'}


def validate(d):
    ix=json.loads((d/'indices.json').read_text())
    source='X2V_PRR_20261216_'+d.name
    assert ix['source']==source
    meta=json.loads((DATA/(source+'.json')).read_text())
    assert meta['width']==3888 and meta['height']==2912
    def offsets(tail,n):
        at=tail.rindex(b'co64')
        sz=tail.rindex(b'stsz')
        assert struct.unpack_from('>I',tail,at+8)[0]==n
        assert struct.unpack_from('>II',tail,sz+8)==(0,n)
        return list(zip(struct.unpack_from('>'+str(n)+'Q',tail,at+12),
                        struct.unpack_from('>'+str(n)+'I',tail,sz+16)))
    original=offsets((d/'tail').read_bytes(),meta['frames'])
    ids=ix['indices']
    assert len(ids)==len(set(ids))==3 and [list(original[k]) for k in ids]==ix['loc']
    with (d/'subset.mov').open('rb') as f:
        f.seek(-131072,2)
        compact=offsets(f.read(),len(ids))
    assert [s for _,s in compact]==[s for _,s in ix['loc']]
    return ids,meta


def pct(x):
    return round(float(np.mean(x))*100,5)


def measure(frame,raw,p):
    h,w=raw.shape
    assert (w,h)==(3888,2912) and np.isfinite(p).all() and p[11]>0
    phases=raw.reshape(h//4,2,2,w//4,2,2).mean(axis=(1,4),dtype='f4').transpose(0,2,1,3)
    phases=phases.reshape(h//4,w//4,4)
    r,g1,g2,b=np.moveaxis(phases,-1,0)
    rgb=np.stack([r,(g1+g2)*.5,b],-1)
    xyz=mul((rgb-256.)/65279.*[p[0]*p[11],p[11],p[1]*p[11]],p[2:11].reshape(3,3))
    lin=mul(xyz,TO_709)
    p3=mul(xyz,TO_P3)
    sites=raw.reshape(h//4,4,w//4,4)
    margin=sites.max(axis=(1,3))<256+.98*65279
    top=phases>=65408
    count=top.sum(-1)
    bins=np.bincount(count.ravel(),minlength=5)
    assert sum(bins)==972*728
    red,ga,gb,blue=np.moveaxis(top,-1,0)
    only=np.stack([red&~(ga|gb|blue),(ga|gb)&~(red|blue),blue&~(ga|gb|red)],axis=-1)
    display_only=(lin.max(-1)>1)&margin
    y=.2126*lin[...,0]+.7152*lin[...,1]+.0722*lin[...,2]
    assert np.isfinite(y).all() and np.isfinite(p3).all()
    return dict(index=frame,bayer_digest=hashlib.sha256(raw).hexdigest()[:16],
                gain=round(float(p[11]),6),wb=p[:2].astype(float).round(5).tolist(),
                top_phase_counts=bins.tolist(),one_phase=pct(count==1),
                one_colour=pct(only.any(-1)),one_colour_rgb=[pct(a) for a in np.moveaxis(only,-1,0)],
                rgb_all_near=pct(red&blue&(ga|gb)),both_green_only=pct(ga&gb&~red&~blue),
                three_phase=pct(count==3),four_phase=pct(count==4),three_or_four=pct(count>=3),
                all_sites_top=pct(sites.min(axis=(1,3))>=65408),all_sites_margin=pct(margin),
                display_only_709=pct(display_only),display_all_709=pct((lin.min(-1)>1)&margin),
                display_luma_709=pct((y>1)&margin),display_only_p3=pct((p3.max(-1)>1)&margin),
                near3_or_more_looser=pct((phases>=64512).sum(-1)>=3),
                near3_or_more_stricter=pct((phases>=65504).sum(-1)>=3))


def run():
    result={}
    for code,scene in NAMES.items():
        d=DATA/code
        ids,metadata=validate(d)
        samples=[measure(i,x,p) for i,x,p in frames(d/'subset.mov',ids)]
        assert len(samples)==3
        result[code]=dict(scene=scene,source_frames=metadata['frames'],rate=metadata['fps'],
                          start=snapshot(d/'tail'),samples=samples)
    return dict(scope='Independent decoded samples, not a continuous exposure series. Percent per whole sampled frame.',
                pixel_grid=[972,728],top_threshold=65408,margin_boundary=256+.98*65279,clips=result)


if __name__=='__main__':
    print(json.dumps(run(),ensure_ascii=False,indent=2,allow_nan=False))
