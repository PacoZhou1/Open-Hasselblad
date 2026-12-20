"""Offline replay. No simulated native identities are attached to decoded movie frames."""
from pathlib import Path
import hashlib
import json
import subprocess
import tarfile

from afternoon import DATA, HERE, R, NAMES, validate, frames, np
from gray import DARK, LIT, WHITE_REF, original
from paired import compare

OUT=R/'audit-af/dr-sensor'
TAR=R/'20261216b5/release/x2v-20261216b5-package.tar'


def grid(raw,black,white,clip_code,origin=(0,0)):
    # The actual grid at origin (0,0) samples only the top-left 2x2 cell
    # of each 32x32 tile. Other even offsets probe sampling sensitivity.
    y,x=origin
    site=[raw[y+a::32,x+b::32].ravel() for a,b in [(0,0),(0,1),(1,0),(1,1)]]
    rgb=[site[0],np.concatenate(site[1:3]),site[3]]
    mass=np.zeros(256,dtype='i8')
    for channel in rgb:
        bins=((channel.astype('f4')-black)*(256/(white-black))).astype('i4').clip(0,255)
        mass+=np.bincount(bins,minlength=256)
    return [[int(c.size) for c in rgb],[int((c>=clip_code).sum()) for c in rgb],
            [int(((c.astype('f4')-black)*(256/(white-black))<1).sum()) for c in rgb],
            mass.tolist()]


def original_frames():
    result=[]
    for clip in [1,2]:
        for run,index in [(DARK,15),(DARK,31),(LIT,31)]:
            notes=[]
            a=original(run,clip,index,notes)
            ob=np.hstack((a[40:2940:9,2:14],a[40:2940:9,3906:3918])).ravel().astype('i4')
            center=int(np.partition(ob,(ob.size-1)//2)[(ob.size-1)//2])
            black=float(ob[abs(ob-center)<=512].mean())
            stats=grid(a[32:2944,16:3904],black,WHITE_REF,64688)
            assert stats[0]==[11102,22204,11102]
            result.append(dict(run=run,clip=clip,index=index,native_id=notes[0]['source_id'],
                               black=round(black,2),stats=stats))
    return result


def samples():
    data=json.loads((OUT/'afternoon.json').read_text())
    result=[]
    for key in NAMES:
        d=DATA/key
        ids,meta=validate(d)
        for (i,raw,p),known in zip(frames(d/'subset.mov',ids),data['clips'][key]['samples']):
            assert known['index']==i and hashlib.sha256(raw).hexdigest()[:16]==known['bayer_digest']
            # Decoded PRR is already normalized; these are proxies. Map decode
            # near-ceiling codes to the last bin while keeping levels intact.
            main=grid(raw,256,65535,65408)
            assert main[0]==[11102,22204,11102]
            variants=[grid(raw,256,65535,65408,(y,x))
                      for y in (0,8,16,24) for x in (0,8,16,24) if y or x]
            thresholds=[grid(raw,256,65535,hi) for hi in (64512,65504)]
            result.append(dict(clip=key,index=i,displayOnlyPct=known['display_only_709'],
                               rawThreePlusPct=known['three_or_four'],stats=main,
                               variants=variants,thresholds=thresholds))
    assert len(result)==24
    return result


def run():
    # Require original native ID + timestamp + committed callback, per take.
    rows=compare()['rows']
    takes=[json.loads((R/'device'/(r['label']+'-take.json')).read_text())['hist'] for r in rows]
    idle=[json.loads(f.read_text()) for f in sorted((R/'device/20261216b5').glob('*/hist.json'))]
    with tarfile.open(TAR) as pack:
        js,=[n for n in pack.getnames() if n.endswith('/ExposureAssistData.js')]
        decode=pack.extractfile(js).read().decode().removeprefix('.pragma library')
    script=decode+'\n'+(HERE/'HighlightGuard.js').read_text()+'\n'+(HERE/'guard_test.js').read_text()
    payload=dict(real=takes,idle=idle,originals=original_frames(),proxies=samples())
    replay=subprocess.run(['node','-e',script],input=json.dumps(payload),text=True,check=True,
                          stdout=subprocess.PIPE)
    return dict(scope='Pure offline decision replay. M snapshots are authenticated fused input. '
                'Source DNGs and nonconsecutive PRR samples are isolated risk estimates only; no votes.',
                **json.loads(replay.stdout))


if __name__=='__main__':
    print(json.dumps(run(),indent=2,allow_nan=False))
