"""Read local X2V MOV tails and stored receiver summaries. No device access."""
from pathlib import Path
import json
import re
import struct
import sys

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
R=ROOT/'local-verification/recovery-20261216'


def elements(b):
    start=0
    while start<len(b):
        size,key=struct.unpack_from('>I4s',b,start)
        assert size>=8 and start+size<=len(b)
        yield key,b[start+8:start+size]
        start+=size


def snapshot(tail):
    b=tail.read_bytes()
    ix=b.rindex(b'moov')-4
    moov,=elements(b[ix:])
    assert moov[0]==b'moov'
    meta=dict(elements(moov[1]))[b'meta']
    parts=dict(elements(meta))
    keys=parts[b'keys']
    labels=[key.decode() for kind,key in elements(keys[8:]) if kind==b'mdta']
    assert len(labels)==struct.unpack_from('>I',keys,4)[0]
    fields={}
    for index,entry in elements(parts[b'ilst']):
        item,=elements(entry)
        assert item[0]==b'data'
        if item[1][:4]==b'\x00\x00\x00\x01':
            fields[labels[int.from_bytes(index,'big')-1]]=item[1][8:].decode()
    return dict(still_iso=int(fields['org.smpte.rdd18.camera.isosensitivity']),
                video_iso=int(fields['org.x2v.raw.nativeVideoISO']),
                video_shutter_ms=1000*float(fields['org.smpte.rdd18.camera.shutterspeed_time']))


def read(d):
    meta=json.loads((d/'meta.json').read_text())
    head,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    info=snapshot(d/'tail')
    quality=(d/'quality').read_text()
    vals=re.search(r'video_iso=(\d+):(\d+)',quality)
    if not vals:
        raise ValueError('missing video ISO evidence')
    rates={24:'C17',25:'C17',30:'D18',50:'G20'}
    result=dict(**info,readout=rates[meta['fps']],rate=meta['fps'],written=meta['frames'],
                observed_video_iso_range=[int(i) for i in vals.groups()],
                gain_first_last=[meta['gain_first'],meta['gain_last']],
                gain_missing_frames=meta['gain_missing_frames'])
    if (d/'hist.json').exists():
        h=json.loads((d/'hist.json').read_text())
        matched=bool(h['pid']==head['pid'] and h.get('hist_sample_fused') and any(
                     h.get('hist_sample_frame_id')==z['native_id'] and
                     h.get('hist_sample_source_us')==z['source_us'] for z in rows))
        result['histogram']=dict(clip_frame_matched=matched,**{k:h[k] for k in
               ['black','white','clip_source_code','clipped_count','raw_max','sample_count']})
    return result


def collect():
    takes={}
    for path in sorted((R/'device').glob('20261216b[15]/*/tail')):
        d=path.parent
        if d.name!='wide' and not d.name.startswith('dr-') and (d/'quality').is_file() and (d/'frames.jsonl').is_file():
            takes[str(d.relative_to(R/'device'))]=read(d)
    return dict(scope='Native AE clip-start snapshot, not per-frame shutter telemetry. Readout from linked rate mapping.',
                samples=takes)


if __name__=='__main__':
    if len(sys.argv)>1:
        print(json.dumps({arg:snapshot(Path(arg)) for arg in sys.argv[1:]},indent=2))
    else:
        print(json.dumps(collect(),indent=2))
