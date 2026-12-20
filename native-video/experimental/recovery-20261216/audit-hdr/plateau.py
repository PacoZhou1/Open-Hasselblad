"""Offline adversarial CFA atlas for A9 + plateau candidates."""
import itertools
import sys
import shutil
import tempfile
import json
import struct
import hashlib
from pathlib import Path
import numpy as np
from pause_check import HERE,ROOT,SRC,OUT,MOTION,H,W,Renderer,LUMA,common,maximum
from test_match import check_copy
import phase_safe
import motion_match

sys.path.insert(0,str(HERE.parent))
import phase_flat
N=(H//8)*(W//8)


def profiles(extra=False):
    if extra:
        for k in ('m6400','a400_plus2','a400'):
            path=ROOT/'local-verification/video-tools-20261110/exposure'/k/'first.mov'
            with path.open('rb')as f:b=f.read(2048)
            i=b.index(b'prrf')-4
            assert i>=0 and b[i+12:i+16]==b'DJI0'
            yield k,np.array(struct.unpack_from('>12f',b,i+28),dtype='f4')
        return
    for k,path in [('motion50',MOTION/'frames-subset.mov'),
                   ('roomnew',next((ROOT/'local-verification/remaining-20261214/roomnew').glob('*.part')))]:
        with path.open('rb') as f: b=f.read(128)
        assert b[40:44]==b'prrf'
        yield k,np.array(struct.unpack_from('>12f',b,64),dtype='f4')


def pack(q):
    assert q.shape==(N,4,4)
    mosaic=q.reshape(H//8,W//8,2,2,2,2)
    return np.ascontiguousarray(np.tile(mosaic,(1,1,1,1,2,2)).transpose(0,2,4,1,3,5)
                                .reshape(H,W),dtype='u2')


def atlas():
    rng=np.random.default_rng(161216)
    cells=np.arange(N)
    pairs=np.array(list(itertools.combinations(range(4),2)))
    for kind in ('dual','rgb_edge','white_transition','constant','alternating','triple'):
        vals=rng.integers(256,64509,size=(N,1,4),dtype='u2')
        q=vals+rng.choice(np.array([0,1024],dtype='u2'),size=(N,4,4))
        ix=pairs[cells%6]
        for i in range(2):q[cells,:,ix[:,i]]=65532
        if kind=='rgb_edge':
            # All four children have the same clipped R/B pair and equal
            # green photosites. Sample 1:3 and 2:2 mixtures separately.
            g=(256+cells%64000).astype('u2')
            q.fill(65532)
            q[:,:,1:3]=g[:,None,None]
            q[:,0,1:3]+=1024
            q[64000:128000,1,1:3]+=1024
            q[128000:,0,1:3]-=512
        elif kind=='white_transition':
            q.fill(65532)
            low=(63000+cells%1508).astype('u2')
            q[cells,:,cells%4]=low[:,None]
            q[cells,0,cells%4]+=1024
            q[cells[::2],1,cells[::2]%4]+=1024
        elif kind=='constant':q[:]=q[:,:1]
        elif kind=='alternating':
            q.fill(28000)
            for i in range(4):
                q[cells,i,cells%4]=65532
                q[cells,i,(cells+1+(i%3))%4]=65532
        elif kind=='triple':
            q.fill(65532)
            low=(256+cells%64000).astype('u2')
            q[cells,:,cells%4]=low[:,None]
            q[cells,0,cells%4]+=1024
            q[cells[64000:],1,cells[64000:]%4]+=1024
        yield kind,q


def summary(q,a,b):
    d=common(b,a)
    y=abs(d@LUMA)
    spread=np.ptp(d,axis=-1)
    k=int(y.argmax())
    i,j=divmod(k,W//8)
    return dict(max_y=maximum(y),max_chroma=maximum(spread),max_rgb=maximum(abs(d)),
                y_over_4=int((y>4.).sum()),rgb_over_4=int((abs(d).max(-1)>4.).sum()),
                worst_y=dict(raw4=q[k].tolist(),before=a[i,j].tolist(),
                             after=b[2*i:2*i+2,2*j:2*j+2].tolist()))


def renderers(tmp,variants):
    for name,variant in variants.items():
        folder=tmp/name
        src=folder/'src'
        shutil.copytree(SRC,src)
        digest=variant.adapt(src)
        yield name,Renderer(folder,src=src),digest


def defects(view,p):
    # R/B flat, channels near matrix cancellation. Add a green defect with
    # isolated neighbours in a regular 32-wide tile and in the right tail.
    q=np.full((N,4,4),65532,'u2')
    q[:,:,1:3]=42933
    q[:,0,1:3]=43957
    raw=pack(q)
    sites=np.array([W*8+9,W*8+15,W*16+W-13,W*16+W-5],dtype='u4')
    raw.ravel()[sites]=65535
    snapshot=hashlib.sha256(raw).digest()
    view.sites=sites
    copy,count=check_copy(view,raw)
    assert count==4
    errors={}
    for s in (8,4):
        view.sites=sites
        repaired,n=view.draw(raw,p,s)
        view.sites=sites[:0]
        reference,_=view.draw(copy,p,s)
        errors[str(s)]=maximum(abs(repaired.astype('i2')-reference))
        assert count==n and errors[str(s)]<=(0 if s==8 else 1)
    assert snapshot==hashlib.sha256(raw).digest()
    return dict(repairs=count,max_channel_error=errors,source_unchanged=True)


def run(variants,name,extra=False):
    OUT.mkdir(parents=True,exist_ok=True)
    report=dict(scope='Synthetic sensor blocks; actual per-frame WB, gain and colour matrix, archived A9 host C. No panel or sensor observations.',
                cells_per_condition=N,versions={},profiles={})
    with tempfile.TemporaryDirectory(dir=OUT) as t:
        tmp=Path(t)
        base=Renderer(tmp)
        base.sites=base.sites[:0]
        engines={}
        for label,r,digest in renderers(tmp,variants):
            r.sites=r.sites[:0]
            report['versions'][label]=digest
            engines[label]=r
        for title,p in profiles(extra):
            cases={}
            for group,q in atlas():
                x=pack(q)
                before=hashlib.sha256(x).digest()
                ref,_=base.draw(x,p,4)
                cases[group]={}
                for label,r in engines.items():
                    m,_=r.draw(x,p,8)
                    b,_=r.draw(x,p,4)
                    assert np.array_equal(b,ref) and before==hashlib.sha256(x).digest()
                    cases[group][label]=summary(q,m,b)
                print(title,group,{label:[r['max_y'],r['max_rgb'],r['rgb_over_4']]for label,r in cases[group].items()},flush=True)
            report['profiles'][title]=dict(wb=p[:2].tolist(),gain=float(p[-1]),cases=cases,
                                           defects={label:defects(r,p)for label,r in engines.items()})
    (OUT/name).write_text(json.dumps(report,indent=2)+'\n')
    return report


if __name__=='__main__':
    import argparse
    import phase_three,phase_guarded
    parser=argparse.ArgumentParser()
    mode=parser.add_mutually_exclusive_group()
    mode.add_argument('--extra',action='store_true')
    mode.add_argument('--real',choices=['guarded','three'])
    args=parser.parse_args()
    if args.real:
        import motion_fast
        import test_match as suite
        suite.OUT=OUT/('plateau-'+args.real)
        suite.OUT.mkdir(parents=True,exist_ok=True)
        motion_fast.adapt=(phase_guarded if args.real=='guarded' else phase_three).adapt
        suite.main(True)
        sys.exit(0)
    extra=args.extra
    run(dict(exact=motion_match,flat=phase_flat,guarded=phase_guarded,three=phase_three),
        'plateau-extra.json' if extra else 'plateau-full.json',extra)
