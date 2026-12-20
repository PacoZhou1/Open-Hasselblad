"""Independent afternoon playback evidence, from device snapshots, not a simulation."""
from pathlib import Path
import hashlib
import json
import numpy as np
import cv2
import subprocess

E=Path(__file__).resolve().parents[4]/'local-verification/recovery-20261216'
V=E/'20261216c2'
REF=E/'audit-play/hdr-output/afternoon'
DEST=E/'afternoon/screening'
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def scene(label,k):
    folder=V/label
    j=json.loads(next(folder.glob('ready-*.json')).read_text())
    r=json.loads((REF/f'ready-{k}.json').read_text())
    orig=next(x for x in json.loads((REF/'manifest.json').read_text())['frames'] if x['serial']==k)
    assert Path(j['source']).stem==orig['source']
    assert r['frameIndex']==j['frameIndex']==orig['frameIndex']
    assert r['repairs']==j['repairs'] and r['hdrReady'] and j['hdrReady']
    row=dict(stem=orig['source'],index=r['frameIndex'],sample_sha256=orig['sampleSHA256'],
             repairs=j['repairs'],generation=j['generation'],exceedWhite=[r['aboveWhite'],j['aboveWhite']])
    for name in ('base','gain'):
        actual=folder/j[name]
        reference=REF/r[name]
        assert sha(reference)==orig['outputSHA256'][r[name]]
        x,y=[cv2.imread(str(path),cv2.IMREAD_UNCHANGED) for path in (reference,actual)]
        assert x.shape==y.shape==(728,972,3)
        d=np.abs(x.astype('i2')-y)
        row[name]=dict(exact=float(np.mean(d==0)),p99=float(np.quantile(d,.99)),
                      max=int(d.max()),mae=float(d.mean()),device_sha=sha(actual))
        assert row[name]['p99']<=1 and row[name]['max']<=(1 if name=='gain' else 5)
    return row

def run():
    summary=json.loads((DEST/'sources.json').read_text())
    assert len(summary['frames'])==360
    pair=[scene(*entry) for entry in [('wood184-hard',8),('lake149-hard',2),('path1167-hard',5)]]
    result=dict(decoder='C2 on camera (Moonshadow) vs host',still_pairs=pair,
        note='The physical panel, actual brightness and motion HDR are NOT established by this check.',
        output={},sections={})
    for name,digest in summary['files'].items():
        assert sha(DEST/name)==digest
        s=json.loads(subprocess.check_output(['ffprobe','-loglevel','error','-show_entries',
            'stream=width,height,pix_fmt,color_range,color_primaries,color_transfer,color_space,nb_frames,duration,codec_tag_string,avg_frame_rate:frame=pts_time',
            '-of','json',str(DEST/name)]))
        t=s['streams'][0]
        assert len(s['streams'])==1 and len(s['frames'])==360
        assert (t['color_primaries'],t['color_transfer'],t['color_space'])==('bt2020','arib-std-b67','bt2020nc')
        assert (t['pix_fmt'],t['color_range'],t['codec_tag_string'])==('yuv420p10le','tv','hvc1')
        assert all(abs(i/30.-float(f['pts_time']))<1e-6 for i,f in enumerate(s['frames']))
        result['output'][name]=dict(**t,sha256=digest)
    for shot in summary['timeline']:
        rows=[v for v in summary['frames'] if v['source']==shot]
        assert len(rows)==90 and len(set(v['metadata'] for v in rows))==1
        result['sections'][shot]=dict(first=rows[0]['frame'],last=rows[-1]['frame'],
            max_abs_midbase=float(max(abs(v['zero_gain_median'])for v in rows)),
            high_p99_median=float(np.median([v['white_delta_p99']for v in rows])))
    result['apple']=subprocess.check_output(['swift','-suppress-warnings',Path(__file__).with_name('verify_apple.swift'),
                                               *sorted(DEST.glob('X2V*.mov'))],text=True)
    (DEST/'verified.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['apple'].strip())
    print('C2 PRR on camera:',[(x['index'],x['repairs'],x['base']['p99'],x['gain']['max'])for x in pair])
if __name__=='__main__':run()
