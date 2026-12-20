"""Controlled clipping with known pre-clip colour, using held-out real RGGB frames.
This is digital re-clipping after decode, not a physical exposure ramp."""
import json
import numpy as np
from host import AFTERNOON, OUT, HERE, Host, read_frames, sha


def simulate(lib,raw,m):
    ref,flags,_=lib.scene(raw,m,4,0)
    safe=(flags&1)>0
    q=raw.reshape(728,2,2,972,2,2).max(axis=(1,4)).transpose(0,2,1,3).reshape(728,972,4)
    green=np.maximum(q[...,1],q[...,2]).astype('i4')-256
    rb=np.maximum(q[...,0],q[...,3]).astype('i4')-256
    for factor in (1.25,2.):
        # Only one colour (green) crosses the simulated rail; both other
        # channels stay safely below 98%. No true clipped target is used.
        ok=safe&(ref.min(-1)>=0)&(green*factor>=65279)&(rb*factor<.98*65279)
        if not ok.any():continue
        target=ref[ok]*factor
        simulated=np.rint(np.clip((raw.astype('f4')-256)*factor+256,0,65535)).astype('u2')
        scores=[]
        for mode in (0,1,2):
            x=lib.scene(simulated,m,4,mode)[0][ok]
            ratio=x/x.max(-1,keepdims=True)
            ideal=target/target.max(-1,keepdims=True)
            chroma=np.max(abs(ratio-ideal),axis=-1)
            weight=np.array([.22897456,.69173852,.07928691],dtype='f4')
            y=np.einsum('ij,j->i',x,weight)
            expected=np.einsum('ij,j->i',target,weight)
            luma=abs(y/expected-1)
            scores.append(np.stack((chroma,luma),axis=1))
        yield np.stack(scores,axis=1)


def summarize(rows):
    if not rows:return {'samples':0}
    z=np.concatenate(rows,axis=0)
    result=dict(samples=len(z),levels=['p50','p95','p99'])
    for i,name in enumerate(['noGuard','legacyNeutral','daylight']):
        q=np.percentile(z[:,i,:],[50,95,99],axis=0)
        result[name]=dict(chroma=q[:,0].tolist(),relativeLuma=q[:,1].tolist())
    diff=z[:,2,0]-z[:,1,0]
    result.update(chromaImprovedOver5points=float(np.mean(diff<-.05)),chromaWorseOver5points=float(np.mean(diff>.05)))
    return result


def run():
    lib=Host()
    output=dict(scope='Synthetic 1.25x and 2x from safe real RGGB, G crosses saturation, R/B stay under 98%. '
                    'Errors before display curve: max absolute normalized RGB change and absolute relative P3 Y change. '
                    'Counts pool pixels and both gains, not unique photosites.',
                header=sha(HERE/'x2v_green.h'),clips={})
    group={'heldOut':[],'tuningClips':[]}
    for d in sorted(AFTERNOON.glob('*/subset.mov')):
        name=d.parent.name
        ids=json.loads((d.parent/'indices.json').read_text())['indices']
        rows=[]
        for _,raw,m in read_frames(d):
            rows.extend(simulate(lib,raw,m))
        category='tuningClips' if name in ('144643','174240','172827','145619') else 'heldOut'
        result=output['clips'][name]=dict(indices=ids,category=category,sourceSHA=sha(d),**summarize(rows))
        group[category].extend(rows)
        print(name,result['samples'],flush=True)
    output.update({k:summarize(v)for k,v in group.items()})
    print(output['heldOut'],output['tuningClips'])
    (OUT/'reclip.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')


if __name__=='__main__':run()
