"""Estimate measured midtone recovery and shadow cost on actual matched raw frames.
No camera or binary edits. Brightness multiplication is a floating decode model.
"""
import sys
import json
from math import log2,sqrt
import numpy as np
from exposure import ROOT

sys.path.insert(0,str(ROOT/'native-video/experimental/dr-curve-20261214'))
from archive import original, LIT, DARK, WHITE_REF


def stats(x):
    return np.percentile(x,[1,5,50,95,99]).round(6).tolist()


def measurements(clip):
    notes=[]
    prior,after=[original(DARK,clip,i,notes) for i in [15,31]]
    bright=original(LIT,clip,31,notes)
    roi=np.s_[48:2928,40:3880]
    bark=[u[roi] for u in (prior,after)]
    black=0.5*sum(float(a.mean()) for a in bark)
    sigma=float((bark[0].astype('f4')-bark[1]).std(dtype='f8',ddof=1)/sqrt(2))
    signal=(bright[roi].astype('f4')-black)/(WHITE_REF-black)
    return signal,dict(shutter_ms=notes[-1]['video_shutter_seconds']*1000,
                       analog=notes[-1]['video_analog'],digital=notes[-1]['video_digital'],
                       video_iso=notes[-1]['video_iso'],dark=black,noise=sigma,
                       signal_max=float(signal.max()),source_ids=[n['source_id'] for n in notes])


def tiles(x):
    # Twelve source parities in each of 1200 non-overlapping 96x96 tiles.
    return x.reshape(30,16,6,40,48,2).mean(axis=(1,4),dtype='f8').reshape(-1)


def test():
    ref,long=measurements(1)
    half,short=measurements(2)
    k=long['shutter_ms']/short['shutter_ms']
    assert k==2 and all(long[x]==short[x] for x in ('video_iso','analog','digital'))
    t=tiles(ref)
    v=tiles(half)
    valid=(t>.025)&(t<.90)&(v>0)
    near=valid&(t>.16)&(t<.20)
    ev=np.log2(v[valid]*k/t[valid])
    ratio=lambda a:a['noise']/(WHITE_REF-a['dark'])
    noise_cost=log2(k*ratio(short)/ratio(long))
    # Explicitly hypothetical +2 EV subject brightness, fixed optical path:
    # do the two non-saturating measurements predict a different clip boundary?
    boosted=4*t
    recovered=k*4*v
    saved=valid&(boosted>=1)&(4*v<1)
    return dict(scope='C17 ISO100. Dark-corrected source values. Fixed 2x metadata gain modeled only; not a calibrated gray card or physical DR.',
        long=long,short=short,software_white=WHITE_REF,
        white_to_theoretical_code_max_ev=log2((65520-long['dark'])/(WHITE_REF-long['dark'])),
        n_tiles_by_phase=int(t.size),trusted=int(sum(valid)),near_18_percent_code=int(sum(near)),
        pct=[1,5,50,95,99],compensated_error_ev=stats(ev),
        near18_error_ev=stats(np.log2(v[near]*k/t[near])) if near.any() else None,
        half_signal_ratio=stats(v[valid]/t[valid]),
        recovered_error_to_reference_pct=stats(100*(k*v[valid]/t[valid]-1)),
        restored_noise_factor=2**noise_cost,restored_noise_ev=noise_cost,
        potential_headroom_ev=log2(k),estimated_span_change_ev=log2(k)-noise_cost,
        actual_clipped_samples=[int((s>=1).sum()) for s in (ref,half)],
        synthetic_2ev_brighter=dict(long_clips_short_not=int(saved.sum()),
            recovery_error_ev=stats(np.log2(recovered[saved]/boosted[saved])) if saved.any() else None))


if __name__=='__main__':
    print(json.dumps(test(),indent=2,allow_nan=False))
