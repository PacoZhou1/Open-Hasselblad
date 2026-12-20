"""Frame-identified fused RAW histograms; no inferred shutter or aligned image claim."""
import json
import math
import struct
from statistics import median
from exposure import R,read


def row(folder):
    header,*records=map(json.loads,(folder/'frames.jsonl').read_text().splitlines())
    clip=read(folder)
    shot=json.loads((R/'device'/(folder.name+'-take.json')).read_text())
    owner=header['pid']
    assert owner==shot['start']['source_pid']
    kept={(r['native_id'],r['source_us']):r['callback_index'] for r in records
          if r['prepare_rc']==0 and r['commit']==1}
    samples=[]
    for h in shot['hist']:
        assert h['hist_sample_fused'] and h['pid']==owner==h['hist_sample_generation']
        fid,ts=h['hist_sample_frame_id'],h['hist_sample_source_us']
        assert ts==h['source_ts_us'] and (fid,ts) in kept
        assert h['white']==64681 and h['clip_source_code']==64688 and h['highlight_valid']
        mass=h['raw_mass']
        assert len(mass)==256 and sum(mass)==sum(h['sample_count'])==44408
        assert sum(h['clipped_count'])<=mass[255] and sum(h['floor_count'])==mass[0]
        value=sum((k+.5)*n for k,n in enumerate(mass))/(256*sum(mass))
        peak=(max(h['raw_max'])-h['black'])/(h['white']-h['black'])
        samples.append(dict(frame=fid,callback=kept[(fid,ts)],black=h['black'],
                            floor=mass[0],clipped=h['clipped_count'],maxima=h['raw_max'],
                            potential_headroom_ev=round(-math.log2(peak),4),
                            clamped_mean_approx=round(value,7)))
    assert samples and len({s['frame'] for s in samples})==len(samples)
    return dict(label=folder.name,owner=owner,ae=shot['ae'],settings=shot['settings'].splitlines(),
                **{k:v for k,v in clip.items() if k!='histogram'},matched=samples,
                sample_count=len(samples)*44408,total_clipped=sum(sum(s['clipped']) for s in samples),
                median_clamped_mean=median(s['clamped_mean_approx'] for s in samples))


def compare():
    rows=[row(R/'device'/'20261216b5'/f'dr-b5-24-{i}') for i in range(4)]
    base=rows[0]
    for r,tv in zip(rows,[80,92,104,80]):
        assert all(r[k]==base[k] for k in ('owner','settings','video_iso','readout','rate'))
        assert r['ae']==dict(av_selected=60,av_current=60,sv_selected=120,sv_current=120,
                             tv_selected=tv,tv_current=tv,exp_mode=0)
        assert {'exposure_control_mode_manual = true','exposure_control_mode_tethered = E_ExposureControlMode_Max(255)',
                'liveview_exposure_control = true'}<=set(r['settings'])
        assert r['video_iso']==12800 and r['observed_video_iso_range']==[12800,12800]
        assert not r['gain_missing_frames'] and r['gain_first_last'][0]==r['gain_first_last'][1]
        assert len(r['matched'])==3
        relative=base['video_shutter_ms']/r['video_shutter_ms']
        assert abs(math.log2(relative)-(tv-80)/12)<1e-6
        gain=base['gain_first_last'][0]*relative
        multiplier=gain/r['gain_first_last'][0]
        stored=struct.unpack('>f',struct.pack('>f',gain))[0]
        mu=r['median_clamped_mean']/base['median_clamped_mean']
        r['estimate']=dict(shutter_ratio=relative,signal_ratio=mu,
            file_gain_target=stored,extra_multiplier_over_first_frame=multiplier,
            compensated_error_ev=math.log2(mu*stored/base['gain_first_last'][0]),
            gain_roundtrip_relative_error=abs(stored/multiplier/r['gain_first_last'][0]-1))
    return dict(scope='B5 24p. 3 authenticated fused histograms per take; MOV AE only at clip start. '
                'Center of each 256-bin RAW histogram approximates its clamped mean. '
                'Relative EV estimates use the first take; camera/scene drift measured by the last. '
                'Gain is a float32 metadata model only: no file or device modified.',
                rows=rows)


if __name__=='__main__':
    print(json.dumps(compare(),indent=2,allow_nan=False))
