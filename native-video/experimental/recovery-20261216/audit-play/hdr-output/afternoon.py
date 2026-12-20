"""Validate 3 original sample tables, frame headers, fixed HDR render, and hashes."""
from verify import send,payload,compare,reference
from samples import OUT,SRC,LOCAL,Renderer,frames,pb
from pathlib import Path
import hashlib, json, struct, tempfile, sys
import numpy as np

def sample(b,n):
    co=b.rindex(b'co64');sz=b.rindex(b'stsz')
    count=struct.unpack_from('>I',b,co+8)[0]
    assert count==struct.unpack_from('>I',b,sz+12)[0] and 0<=n<count
    assert b[b.rindex(b'stsd')+16:][:4]==b'aprn'
    return [struct.unpack_from('>Q',b,co+12+8*n)[0],struct.unpack_from('>I',b,sz+16+4*n)[0]]

def digest(b):return hashlib.sha256(b).hexdigest()

def export(dst):
    dst.mkdir(exist_ok=False)
    serial=0
    doc=dict(schema=1,scope='Three isolated samples per movie; original offsets from tail, verified sample sizes. Not a full source hash or on-camera decoding.',
             binary_sha256=pb.sha(OUT/'frame'),decoder_sha256=pb.sha(pb.DEC),headroomStops=2,
             indexBase=0,frames=[])
    with tempfile.TemporaryDirectory(dir=OUT) as tmp:
        renderer=Renderer(Path(tmp),src=SRC)
        for name in ('174240','172827','144643'):
            d=LOCAL/'recovery-20261216/afternoon'/name
            paths=[d/file for file in ('indices.json','tail','subset.mov')]
            inputs={p.name:pb.sha(p)for p in paths}
            orig=json.loads(paths[0].read_text())
            assert orig['source']=='X2V_PRR_20261216_'+name
            tail=paths[1].read_bytes();b=paths[2].read_bytes()
            assert len(orig['indices'])==len(orig['loc'])==3
            for k,(idx,raw,p) in enumerate(frames(paths[2],orig['indices'])):
                serial+=1
                loc=sample(tail,idx)
                off,size=sample(b,k)
                assert loc==orig['loc'][k] and loc[1]==size and loc[0]+size<=orig['size']
                blob=b[off:off+size]
                assert struct.unpack_from('>I4s',blob)==(size,b'prrf') and len(blob)==size
                assert blob[20:26]==bytes(6) and (np.array(struct.unpack_from('>12f',blob,28))==p).all()
                a=send(dst,serial,idx,payload(raw,p,renderer.sites,pad=80))
                r=reference(renderer,raw,p)
                check=compare(a,r,2.)
                j=a['info']
                files=[j[f] for f in ('sdr','base','gain','hlg')]+[f'ready-{serial}.json']
                high=(r['corrected'].reshape(728,4,972,4).max(axis=(1,3))<.98*65279+256)
                highlight=high & (r['p3'].max(-1)>1) & (r['p3'].min(-1)>=0) & ~r['over']
                assert not (r['fade'][high]>0).any()
                row=dict(serial=serial,source=orig['source'],sourceTime=name,frameIndex=idx,
                    subsetIndex=k,originalOffset=loc[0],subsetOffset=off,sampleBytes=size,
                    sampleSHA256=digest(blob),rawSHA256=digest(raw.tobytes()),sourceFilesSHA256=inputs,
                    originalMetadataHeaderSHA256=digest(blob[:76]),bayer='RGGB',wbRB=p[:2].tolist(),
                    matrix=p[2:11].tolist(),gain=float(p[11]),senselRange=65279,
                    panelRows=728,outputSHA256={file:pb.sha(dst/file)for file in files},
                    reference=check,highlight_safe=int(highlight.sum()),diagnostics=j)
                doc['frames'].append(row)
                print(name,k,idx,row['highlight_safe'],j['fullyClipped'],j['repairs'],flush=True)
            assert inputs=={p.name:pb.sha(p)for p in paths}
    assert len(doc['frames'])==9
    doc['readySHA256']=pb.sha(dst/'ready.json')
    (dst/'manifest.tmp').write_text(json.dumps(doc,indent=2)+'\n')
    (dst/'manifest.tmp').replace(dst/'manifest.json')

if __name__=='__main__':
    export(OUT/(sys.argv[1] if len(sys.argv)>1 else 'afternoon'))
