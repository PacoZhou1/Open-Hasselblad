"""Read one bench XDR1 run locally. No sensor DR is assigned to one recording."""
import argparse
import json
from pathlib import Path

import numpy as np

from batch_manifest import HEADER, RECORD, audit_recording
from candidate import OUT, check, h
from sweep import ALL_TOP, N, measure, dark_issues


def inspect(data):
    packet=audit_recording(data)
    images=[]
    hashes=set()
    for i,row in enumerate(packet['rows']):
        frame=data[i*RECORD+HEADER.size:(i+1)*RECORD]
        words=np.frombuffer(frame,'<u2').reshape(N,N)
        check(not (words & 15).any(),'expected LE16 x16')
        key=h(frame)
        check(key==ALL_TOP or key not in hashes,'replayed tile')
        check(row['software_white']==64681.,'unknown white reference')
        hashes.add(key)
        row['tile_sha256']=key
        images.append(words)
    array=np.stack(images)
    levels=[r['optical_black'] for r in packet['rows']]
    ob=float(np.mean(levels))
    phases={}
    for y in range(6):
        for x in range(2):
            p=measure(array,(y,x))
            p['mean_minus_ob']=p['mean']-ob
            p['if_used_as_dark']=dark_issues(dict(p,optical_black=ob))
            phases[f'y{y}x{x}']=p
    return dict(xdr1=packet,scope='Decoded camera-input tile, no guarantee of applied shutter latency',
                file_sha256=h(data), optical_black_mean=ob, optical_black_span=float(np.ptp(levels)),
                source_phases=phases, measured_scene_DR_EV=None,
                missing='Need stationary dark, calibrated low-light brackets, middle response and saturation sweep.')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('input',type=Path)
    path=parser.parse_args().input.resolve()
    check(path.stat().st_size==590432,'truncated packet')
    summary=inspect(path.read_bytes())
    OUT.mkdir(parents=True,exist_ok=True)
    dest=OUT/('xdr-'+summary['file_sha256'][:16]+'.json')
    dest.write_text(json.dumps(summary,indent=2,allow_nan=False)+'\n')
    print('first sample',summary['xdr1']['rows'][0])
    print('optical black',summary['optical_black_mean'],'DR not measured from one take')
    print(dest)
