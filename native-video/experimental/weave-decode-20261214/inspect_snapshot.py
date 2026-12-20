"""Measure D30 odd-green and blue site responses before and after reconstruction.
This is a signal consistency check; natural-scene residuals are not a flat-field calibration.
"""
from pathlib import Path
import numpy as np
import json,sys

DT=np.dtype([('magic','<u4'),('id','<u4'),('ordinal','<u4'),('iso','<u4'),
             ('black','<f4'),('white','<f4'),('filter','<u4'),('reserved','<u4'),
             ('sample','<u2',(9,2,96,160))])
def camera_pair(d):
    p=d/'weave.bin'
    assert p.stat().st_size==DT.itemsize*6
    pairs=np.fromfile(p,dtype=DT)
    assert np.all(pairs['magic']==0x31563258) and np.array_equal(pairs['ordinal'],np.arange(3,39,6))
    hdr,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    assert hdr['fps']==30 and hdr['committed']==len(rows)
    for r in pairs:
        n=int(r['ordinal'])-1
        assert rows[n]['native_id']==r['id'] and rows[n]['commit']==1
    return pairs

def fold(v):
    # v is one Bayer sub-lattice [frames, tiles, 48, 80]. Only evaluate
    # interior rows, and exclude saturation in all three samples.
    data=[]
    for k in range(3):
        ind=np.arange(1,47)
        ind=ind[ind%3==k]
        a=v[...,ind,:];up=v[...,ind-1,:];dn=v[...,ind+1,:]
        mid=(up+dn)*.5
        m=(mid>1300)&(up<60000)&(dn<60000)&(a<64000)
        stable=m&(np.abs(up-dn)<np.maximum(200,.1*mid))
        if not stable.sum():data.append(None);continue
        delta=(a-mid)[stable]
        data.append(dict(n=int(stable.sum()),residual_p50=float(np.median(abs(delta))),
                         median_offset=float(np.median(delta)),p95=float(np.percentile(abs(delta),95)),
                         tile_count=int(stable.any((0,2,3)).sum())))
    return data
def evaluate(p):
    raw=p['sample'][:,:,0].astype(np.float64)
    after=p['sample'][:,:,1].astype(np.float64)
    black=p['black'].astype(np.float64)[:,None,None,None]
    gain=np.minimum(np.floor(65279.*32768./(p['white'][:,None,None,None]-black)+.5),65535.)
    bias=np.maximum(np.floor(black*gain+.5)-(256<<15),0.)
    def linear(v):return np.clip(np.floor((v*gain-bias+16384.)/32768.),0,65535)
    normalized=linear(raw)
    ref=linear(np.floor((raw[:,:,3:93:6]+raw[:,:,7:97:6]+1.)/2.))
    result={}
    for x,channel in [(0,'G'),(1,'B')]:
        before=normalized[...,1::2,x::2]
        post=after[...,1::2,x::2]
        y=np.arange(5,94,6)
        # Exclude the bottom row of the tile; its support is outside.
        a=after[...,y,x::2]; orig=normalized[...,y,x::2]; pred=ref[...,x::2]
        valid=(orig<65000)&(orig>512)&(pred<65000)&(pred>512)
        assert valid.sum()>0
        result[channel]=dict(before=fold(before),after=fold(post),eligible=int(valid.sum()),
          follows_input=float(np.mean((a==orig)[valid])),
          follows_vertical=float(np.mean((a==pred)[valid])),
          input_median_delta=float(np.median(np.abs(a-orig)[valid])),
          vertical_median_delta=float(np.median(np.abs(a-pred)[valid])))
    return dict(ids=p['id'].tolist(),filter=p['filter'].tolist(),black=p['black'].tolist(),stats=result)
if __name__=='__main__':
    d=Path(sys.argv[1])
    v=evaluate(camera_pair(d))
    (d/'tile_stats.json').write_text(json.dumps(v,indent=2)+'\n')
    for c,a in v['stats'].items():print(c,a)
