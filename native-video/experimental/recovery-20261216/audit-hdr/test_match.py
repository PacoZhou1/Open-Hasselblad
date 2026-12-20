"""Compare stock A9 and the isolated near-ceiling playback exception."""
import shutil
import time
import motion_match
from pause_check import (ct,Path,json,tempfile,np,hashlib,SRC,MOTION,ROOT,OUT,W,H,
                         pin,frames,compact,stats,common,maximum,Renderer,sha,pct,LUMA)


def check_copy(r,raw):
    f=r.lib.repaired
    f.argtypes=[ct.c_void_p,ct.c_void_p,ct.c_size_t];f.restype=ct.c_int
    copy=raw.copy()
    patched=f(copy.ctypes.data,r.sites.ctypes.data,r.sites.size)
    assert patched>=0
    return copy,patched


def speed(a,b,x,p):
    # Interleave order to avoid favouring one implementation as clocks move.
    out=[[],[]]
    for k in range(14):
        for j in (k%2,1-k%2):
            start=time.perf_counter_ns()
            (a,b)[j].draw(x,p,8)
            if k>=2:out[j].append((time.perf_counter_ns()-start)/1e6)
    q=np.median(out,axis=1)
    return dict(trials=len(out[0]),old_ms=round(float(q[0]),4),new_ms=round(float(q[1]),4),
                ratio=round(float(q[1]/q[0]),4))


def target(raw):
    # Eligibility in the 4x control's own phase domain, after DPC.
    p=raw.reshape(H//4,2,2,W//4,2,2).sum((1,4),dtype='u4')
    m=p.max(axis=(1,3))>4*64512
    return m.reshape(H//8,2,W//8,2).any((1,3))


def case(index,x,p,old,new,bench=False,exact=True):
    digest=hashlib.sha256(x).hexdigest()
    a,n0=old.draw(x,p,8)
    b,n1=old.draw(x,p,4)
    c,n2=new.draw(x,p,8)
    d,n3=new.draw(x,p,4)
    assert n0==n1==n2==n3 and np.array_equal(b,d)
    assert hashlib.sha256(x).hexdigest()==digest
    copy,n4=check_copy(new,x)
    assert n4==n0
    sites=new.sites
    try:
        new.sites=sites[:0]
        full8,_=new.draw(copy,p,8)
        full4,_=new.draw(copy,p,4)
    finally:
        new.sites=sites
    assert np.array_equal(full8,c)
    assert maximum(abs(full4.astype('i2')-d))<=1
    mask=target(copy)
    changed=(a!=c).any(-1)
    assert not (changed & ~mask).any()
    pre=common(b,a);post=common(b,c)
    assert not (np.abs(post)>np.abs(pre)+1.01).any()
    near_max=maximum(np.abs(post[mask])) if mask.any() else 0
    if exact: assert near_max<=1.25
    iy,ix=np.unravel_index(abs(pre@LUMA).argmax(),mask.shape)
    row=dict(index=index,decoded_sha256=digest,patches=n0,exact_4=True,
             local_dpc_8_exact=True,local_dpc_4_max_error=maximum(abs(full4.astype('i2')-d)),
             near_pct=pct(mask),changed_pct=pct(changed),touched_unaffected=0,
             before=stats(pre),after=stats(post),near_max_channel_delta=near_max,
             near_max_y_before=maximum(abs((pre@LUMA)[mask])) if mask.any() else 0,
             near_max_y_after=maximum(abs((post@LUMA)[mask])) if mask.any() else 0,
             worst_before_8=a[iy,ix].tolist(),fixed_8=c[iy,ix].tolist(),
             worst_before_4_average=(pre[iy,ix]+a[iy,ix]).tolist())
    if bench:row['render_time']=speed(old,new,x,p)
    return row


def synthetic(old,new):
    # One line-pair/2-column tail, two defects in a common tile, and
    # high-contrast groups where neighbouring channels are near the ceiling.
    x=np.tile(np.array([[42000,65535],[65535,64000]],'u2'),(H//2,W//2))
    sites=np.array([W*8+8,W*8+14,W*16+W-12,W*16+W-4],dtype='u4')
    x.ravel()[sites]=65535
    p=np.array([1,1]+[0]*9+[1.7],dtype='f4')
    orig=old.sites,new.sites
    try:
        old.sites=new.sites=sites
        result=case('DPC + edge tail',x,p,old,new)
        assert result['patches']==4
        x.ravel()[W*16+W-6]=65535
        _,patches=check_copy(new,x)
        assert patches==3
        result['with_saturated_neighbour_patches']=patches
    finally:
        old.sites,new.sites=orig
    return result


def main(fast=False):
    if fast:
        from motion_fast import adapt
    else:
        adapt=motion_match.adapt
    report=dict(scope='Mac CPU A9 C renderer on local decoded frames; 12 interleaved one-thread timings per selected scene, no decoder or Qt/panel timing.',
                pins=pin(),clips={})
    with tempfile.TemporaryDirectory(dir=OUT)as name:
        tmp=Path(name)
        src=tmp/'staged'
        shutil.copytree(SRC,src)
        report['variant_sha256']=adapt(src)
        report['fast_experiment']=fast
        a=Renderer(tmp);b=Renderer(tmp,src=src)
        report['stress']=synthetic(a,b)
        out=report['clips']
        movie=MOTION/'frames-subset.mov'
        e=json.loads((MOTION/'optical.json').read_text())['frames']
        original=sha(movie)
        out['motion50']=[case(i,x,p,a,b,i in (124,383),not fast)
                         for i,x,p in frames(movie,list(map(int,e)),e)]
        assert sha(movie)==original
        print('motion50',out['motion50'][1],flush=True)
        for take in ('roomref','roomnew','roomfir'):
            src=ROOT/'local-verification/remaining-20261214'/take
            partial=next(src.glob('*.part'))
            saved=sha(partial)
            folder=tmp/take;folder.mkdir()
            for k in ['clip','size','tail','meta.json',partial.name]:
                (folder/k).write_bytes((src/k).read_bytes())
            with compact(folder,12) as (movie,n):
                assert n==12
                indices=[i if i in (0,5,11) else None for i in range(n)]
                out[take]=[case(i,x,p,a,b,i==0,not fast) for i,x,p in frames(movie,indices)]
            assert sha(partial)==saved
            print(take,out[take][0]['render_time'],flush=True)
        (OUT/('motion-fast.json' if fast else 'motion-match.json')).write_text(json.dumps(report,indent=2)+'\n')


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument('--fast',action='store_true')
    main(cli.parse_args().fast)
