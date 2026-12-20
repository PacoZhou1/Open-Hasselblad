"""Analyse untouched pre-encoder 24p MODE21 DNGs; NOT a physical DR measurement."""
import json
import math
import sys
from pathlib import Path

import numpy as np
import tifffile

from candidate import ROOT, OUT, check, h

sys.path.insert(0,str(ROOT/'local-verification'))
from decode_raw_native_metadata_v20e import decode

DARK = '013949'
LIT = '011701'
AUDIT = ROOT / 'research/full-fov-pipeline/grok-banding-independent-20261012/banding/hardware-exposure'
WHITE_REF = 64681  # 13b software normalization constant. NOT a measured saturation level.


def original(run, clip, frame, notes=None):
    src = ROOT / ('native-video/outputs/source-isolated-'+run)
    p = src/'dng-sample-readback'/f'clip{clip}-frame-{frame:06d}-UNCALIBRATED.dng'
    data = json.loads((p.parent/'report.json').read_text())
    candidates = [s for s in data['samples'] if Path(s['path']).name == p.name]
    check(data['passed'] and len(candidates)==1 and h(p.read_bytes())==candidates[0]['sha256'], p)
    ledger=src/'device-run'/('dng.metadata.jsonl' if clip==1 else 'dng2.metadata.jsonl')
    row=decode(json.loads(ledger.read_text().splitlines()[frame+1]))
    check(row['source_id']==candidates[0]['native_id'] and row['metadata_state']=='read'
          and row['index']==frame, 'frame identity')
    f=row['fields']
    for k,v in [('video_iso',100),('video_sensor_analog_gain_raw',2000),('video_sensor_digital_gain_raw',1000),
                ('video_shutter_seconds',0.009843134321272373 if clip==1 else 0.004921567160636187)]:
        check(f[k]['state']=='copied' and f[k]['value']==v,k)
    a = tifffile.imread(p)
    check(a.shape==(2946,3920) and a.dtype=='<u2' and not (a & 15).any(), p)
    if notes is not None:
        # Match the 13b PRR_PRE_GEOM_MODE21 optical black strips and +/-32
        # raw code window around the lower median; exclude transport padding.
        ob=np.hstack((a[40:2940,2:14],a[40:2940,3906:3918])).reshape(-1).astype('i4')
        k=(ob.size-1)//2
        center=int(np.partition(ob,k)[k])
        used=ob[abs(ob-center)<=32*16]
        area=a[32:2944,16:3904]
        notes.append(dict(run=run,clip=clip,index=frame,source_id=row['source_id'],
            source_us=row['native_timestamp_raw'],sha256=h(p.read_bytes()),
            exact_exposure_frame_match_proven=row['exact_exposure_frame_match_proven'],
            video_iso=f['video_iso']['value'],video_shutter_seconds=f['video_shutter_seconds']['value'],
            video_analog=f['video_sensor_analog_gain_raw']['value'],
            video_digital=f['video_sensor_digital_gain_raw']['value'],
            still_isp_digital_not_video=f['still_isp_digital_gain_raw'].get('value'),
            extra_tag_states={k:f[k]['state'] for k in ['black_level_dng_tag','bit_depth_status',
               'sensor_mode_prefix_raw','sensor_shutter_mode_raw']},
            white_level_tag='outside 13-tag XMD1 reader',ob_u16=float(used.mean()),ob_retained=int(used.size),
            area_mean_u16=float(area.mean()),area_minus_ob_u16=float(area.mean()-used.mean())))
    return a


def phase_stats(a,b,flat):
    # Preserve the observed pedestal; do not infer read noise from a processed/smoothed row.
    u = a.astype('f8')
    v = b.astype('f8')
    black = (u.mean()+v.mean())/2
    noise = (u-v).std(ddof=1)/math.sqrt(2.)
    signal = flat.astype('f8').mean()-black
    return dict(pixels=a.size, black_u16=float(black), dark_noisesigma_u16=float(noise),
                dark_noisesigma_source_steps=float(noise/16.),
                dark_mean_change_u16=float((v-u).mean()), bright_minus_dark_u16=float(signal),
                flat_peak_measured_u16=int(flat.max()),
                code_span_to_temporal_dark_ev_only=math.log2((WHITE_REF-black)/noise))


def analyse(clip):
    notes=[]
    a,b = [original(DARK,clip,n,notes) for n in [15,31]]
    lit = original(LIT,clip,31,notes)
    # 4:3 product window; report SENSOR coordinates, not cropped y%6.
    roi=np.s_[32:2944,16:3904]
    phases={}
    for y in range(6):
        for x in range(2):
            r=np.s_[(y-32)%6::6,x::2]
            phases[f'y{y}x{x}']=phase_stats(*(i[roi][r] for i in (a,b,lit)))
    center=np.s_[1392:1584,1864:2056]
    marker=phase_stats(*(i[center] for i in (a,b,lit)))
    return {'phases':phases,'central_tile_mixed_for_dark_only':marker,'xmd_source_and_ob':notes}


def summarize():
    match=json.loads((AUDIT/'judge-dark-013949.json').read_text())
    response=json.loads((AUDIT/'judge-011701.json').read_text())
    check(match['matched_011701_settings'] and match['passed'] and response['passed'],'pair failed')
    for c in ['clip1','clip2']:
        check(match['gains'][c+'_video_iso']==100 and match['gains'][c+'_video_analog']==2000,'gain')
        check(match['video_shutter_seconds'][c]==response['video_shutter_seconds'][c],'integration')
    left,right=analyse(1),analyse(2)
    phases1=left['phases']; phases2=right['phases']
    allph=[*phases1.values(),*phases2.values()]
    def bounds(k):
        vals = [d[k] for d in allph]
        return [min(vals),max(vals)]
    ratios={k:phases2[k]['bright_minus_dark_u16']/phases1[k]['bright_minus_dark_u16'] for k in phases1}
    dark=[r for stage in (left,right) for r in stage['xmd_source_and_ob'] if r['run']==DARK]
    return {'scope':'Archived C17 24p source DNGs. Verified frame-id XMD1 at all 6 samples; native exposure history can lag. Not SNR-1 DR.',
            'frames':'013949 clips 1,2 each frame 15/31 (dark); 011701 clips 1,2 frame 31 (scene).',
            'native_iso':100,'native_analog_field':2000,'native_sensor_digital_field':1000,
            'shutter_us':[match['video_shutter_seconds'][c]*1e6 for c in ['clip1','clip2']],
            'mask':'x=16:3904 y=32:2944; offsets below in uncropped source coordinates',
            'min_max_black_u16':bounds('black_u16'),
            'dark_optical_black_u16':[min(q['ob_u16'] for q in dark),max(q['ob_u16'] for q in dark)],
            'max_absolute_dark_area_ob_delta_u16':max(abs(q['area_minus_ob_u16']) for q in dark),
            'min_max_temporal_noise_u16':bounds('dark_noisesigma_u16'),
            'min_max_temporal_noise_steps':bounds('dark_noisesigma_source_steps'),
            'normalizer_software_white_reference':WHITE_REF,
            'min_max_nominal_span_to_dark_sigma_ev':bounds('code_span_to_temporal_dark_ev_only'),
            'bright_max_u16':max(d['flat_peak_measured_u16'] for d in allph),
            'measured_saturation_u16':None,'measured_scene_DR_EV':None,
            'why_not_DR':'No sweep to saturation, no near-floor SNR sweep; only one source dark pair per setting.',
            'exposure_half_ratio_by_phase':ratios,'clip1':left,'clip2':right}


if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    summary=summarize()
    (OUT/'archive.json').write_text(json.dumps(summary,indent=2)+'\n')
    for k,v in summary.items():
        if k not in ['clip1','clip2']:
            print(k,v)
