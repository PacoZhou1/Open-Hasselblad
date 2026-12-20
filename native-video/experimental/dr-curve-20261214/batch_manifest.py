"""Convert offline little-endian dr_batch recordings into a sweep manifest.

A manifest belongs to exactly one set of optics, mode, gain and exposure series.
Neither selects a camera mode nor obtains samples itself. All exports under OUT.
"""
import argparse
import json
from pathlib import Path
import struct

from candidate import OUT, check, h
from sweep import N, validate

HEADER = struct.Struct('<QIfIiiI')
RECORD = HEADER.size + 2*N*N
TRAILER = struct.Struct('<8I')
NOTES = struct.Struct('<ffI4i3I')
XDR_BYTES = RECORD*8 + TRAILER.size + 8*NOTES.size
assert RECORD == 73760
assert XDR_BYTES == 590432


def audit_recording(data):
    """Decode the 8-borrowed-tile recording trailer. An XMD read is not a
    guarantee of zero EXPM delay: maintain stable controls before the clip."""
    check(len(data)==XDR_BYTES,'xdr size')
    start=8*RECORD
    magic,size,fps,mode,clip,written,count,proven=TRAILER.unpack_from(data,start)
    check(magic==0x31524458 and size==352 and count==8 and proven==0,'xdr version')
    check((mode,fps) in ((17,24),(17,25),(18,30),(20,50)) and clip and written>=16,'xdr clip')
    rows=[]
    for n in range(count):
        ts,ident,tv,iso,analog,digital,zero=HEADER.unpack_from(data,n*RECORD)
        ob,sw,nb,*other=NOTES.unpack_from(data,start+TRAILER.size+n*NOTES.size)
        status,seq,idx=other[-3:]
        check(ob>0 and ob<sw<=65535 and nb<=4 and seq==ident and idx==n+8,'xdr fields')
        check(ts and ident and not zero and tv>0 and tv*fps<1.001 and iso and analog>0
              and digital>0,'xdr metadata')
        if rows:
            check(ident==rows[-1]['seq']+1 and .899<=(ts-rows[-1]['ts_us'])*fps/1e6<=1.101,
                  'nonsequential capture')
            check((tv,iso,analog,digital)==(rows[-1]['tv'],rows[-1]['iso'],rows[-1]['analog'],
                                           rows[-1]['digital']), 'gain/timing shifted')
        rows.append(dict(optical_black=ob,software_white=sw,black_level_dng=other[:nb] if nb else None,
                         bit_depth_status=status or None,seq=seq,mov_index=idx,ts_us=ts,tv=tv,
                         iso=iso,analog=analog,digital=digital))
    return dict(readout=mode,fps=fps,clip=clip,written=written,source_frame_id_match=True,
                physical_exposure_frame_match_proven=False,native_white=None,rows=rows)


def convert(spec_path, destination):
    cfg=json.loads(spec_path.read_text())
    check(cfg['schema']=='x2v-dr-batch-v1' and cfg['stage']=='source_le16_lshift4', 'source')
    check(cfg['stable_light_confirmed'] is True and cfg['unprocessed'] is True,'invalid acquisition')
    root=spec_path.resolve().parent
    output=dict(schema='x2v-dr-v1',side=N,origin_xy=[1864,1392],stage=cfg['stage'],
                stable_light_confirmed=True,unprocessed=True,levels=[])
    blobs=[]
    for i,group in enumerate(cfg['levels']):
        file=(root/group['batch']).resolve()
        check(root in file.parents and file.stat().st_size in (8*RECORD,XDR_BYTES),'batch bytes')
        data=file.read_bytes()
        check(h(data)==group['sha256'],'batch tamper/corruption')
        level=dict(kind=group['kind'],frames=[],attenuation_ev=group.get('attenuation_ev',0),
                   calibrated_neutral=group.get('calibrated_neutral',False))
        if len(data)==XDR_BYTES:
            audit=audit_recording(data)
            check((audit['readout'],audit['fps'])==(cfg['mode'],cfg['fps']), 'readout mismatch')
            level['recording']=audit
        for n in range(8):
            off=n*RECORD
            ts,ident,tv,iso,analog,digital,zero=HEADER.unpack_from(data,off)
            check(zero==0 and ts>0 and ident>0,'bad frame')
            raw=data[off+HEADER.size:off+RECORD]
            name=f'{i:03d}_{n}_{ident}.le16'
            frame=dict(file=name,sha256=h(raw),seq=ident,ts_us=ts,exposure_us=tv*1e6,
                       mode=cfg['mode'],fps=cfg['fps'],f_number=group['f_number'],
                       video_iso=iso,analog=analog,sensor_dgain=digital,
                       temperature_c=group.get('temperature_c'))
            blobs.append((name,raw))
            level['frames'].append(frame)
        output['levels'].append(level)
    validate(output)
    check(OUT.resolve() in destination.resolve().parents, 'output location')
    destination.mkdir(parents=True,exist_ok=False)
    for name,raw in blobs:
        (destination/name).write_bytes(raw)
    manifest=destination/'sweep-input.json'
    manifest.write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
    return manifest


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('spec',type=Path)
    ap.add_argument('label',help='new folder name under local verification')
    args=ap.parse_args()
    check(args.label.isascii() and args.label.replace('-','').replace('_','').isalnum(),'label')
    print(convert(args.spec,OUT/args.label))
