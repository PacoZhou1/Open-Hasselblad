"""Predicted SUB output from bracketing AE and the archived linear player colours.

No claim that hardware executes our interpolation, or even that the ISP sees the
same input gamut. This is a quantitative test of candidate LUTs, not a monitor dump.
"""
import json
import struct

import numpy as np

from candidate import OUT, check, gamma_luts, shoulder, srgb, K
from display_audit import BASE, read, percent


def code(rgb):
    return np.rint(srgb(rgb)*255.).astype('u1')


def lookup(x, ev, axis, table):
    """Bilinear estimate, positive EV and sample index axes."""
    hi = max(1,min(len(axis)-1,np.searchsorted(axis,ev)))
    alpha = (ev-axis[hi-1])/(axis[hi]-axis[hi-1])
    row = ((1-alpha)*table[hi-1] + alpha*table[hi])/1023.
    return np.interp(x,np.arange(257)/256.,row)


def preview_gain(path):
    a = path.read_bytes()
    isp,gamma,simul = [struct.unpack_from('<I',a,i)[0] for i in (0x64,0x90,0x9c)]
    return isp/4096, gamma/256, simul/256


def hue_degrees(v):
    r,g,b = np.moveaxis(v,-1,0)
    return np.rad2deg(np.arctan2(np.sqrt(3)*(g-b),2*r-g-b))


def hue_drift(a,b):
    return np.abs((hue_degrees(a)-hue_degrees(b)+180)%360-180)


def assess(path,axis,base,lut):
    ae = preview_gain(path/'ae_before.bin')
    tail = preview_gain(path/'ae_after.bin')
    if ae!=tail:
        return {'skipped':'AE varied between readings'}
    gain=ae[0]*ae[1]*2**ae[2]
    a,rgb,meta=read(path/'first.mov')
    if abs(gain-meta)>1e-4:
        return {'skipped':'bracket does not match MOV'}
    extra=2.**ae[2]
    if extra==1:
        check(np.array_equal(base[0],lut[0]),'zero simulation EV changed')
    margin=a.reshape(a.shape[0]//4,4,a.shape[1]//4,4).max(axis=(1,3))<.98*65279+256
    norm=rgb/extra
    old=lookup(norm,ae[2],axis,base)
    new=lookup(norm,ae[2],axis,lut)
    old8=np.rint(old*255).astype('u1')
    new8=np.rint(new*255).astype('u1')
    was=(old8.min(-1)==255)&margin
    now=(new8.min(-1)==255)&margin
    report=dict(sim_ev=ae[2], metadata_gain=float(meta), over_before_table_pct=percent(norm.max(-1)>=1),
                changed_display_pct=percent((new8!=old8).any(-1)),
                white_with_margin_before_pct=percent(was),white_with_margin_after_pct=percent(now))
    if was.any():
        y=new8[was].astype('f4')
        report['brightness_p5_p95_on_old_white']=np.round(np.percentile(
            y[:,0]*.2126+y[:,1]*.7152+y[:,2]*.0722,[5,95]),2).tolist()
    if extra==1:
        check(report['changed_display_pct']==0,'unexpected EV=0 change')
    return report


def check_colour(axis,lut):
    # Fixed synthetic linear RGB, not chart measurements.
    samples = np.array([[.18,.18,.18],[.72,.48,.29],[.92,.58,.4],[1.6,.78,.45],
                        [2.15,.45,.15],[.12,.68,1.8],[.32,2.1,.65],[2.8,1.25,.97]])
    rgb=samples[1:]
    player=shoulder(samples)
    isp=lookup(samples/4,2.,axis,lut)
    back=np.where(isp<=.04045,isp/12.92,((isp+.055)/1.055)**2.4)
    check(np.max(hue_drift(rgb,player[1:]))<1e-8,'common scaling hue')
    check(np.array_equal(samples[0],player[0]),'changed 18% gray')
    return [{'rgb':a.tolist(),'player':b.tolist(),'preview':c.tolist(),
             'preview_hue_drift_deg':round(float(hue_drift(a,d)),3) if i else None}
            for i,(a,b,c,d) in enumerate(zip(samples,code(player),np.rint(isp*255).astype('u1'),back))]


def raw_anchor(tag):
    cap=json.loads((BASE/'video-tools-20261110/exposure'/tag/'capture.json').read_text())
    return dict(clip_gain=cap['metadata']['gain_first'],
                **{k:{j:cap[k][j] for j in ['fps','black','white','clip_source_code','raw_max','clipped_count','sample_count']}
                   for k in ['RAW_before','RAW_after']})


def main():
    base,lut,ev,_=gamma_luts()
    results={}
    for group in ['exposure-reference-lit','exposure-reference-full']:
        for mov in sorted((BASE/'incident-20261110'/group).glob('*/first.mov')):
            results[group+'/'+mov.parent.name]=assess(mov.parent,ev,base,lut)
    n_idle=sum(t.get('sim_ev')==0 for t in results.values())
    n_changed=sum(t.get('changed_display_pct',0)>0 for t in results.values())
    check(n_idle>0 and n_changed>0,'no contrast in archive')
    lim=check_colour(ev,lut)
    saved=dict(scope='SUB gamma interpolation on player RGB, not real ISP readback', cases=results,
               unchanged_zero_sim_ev=n_idle,positive_change=n_changed,synthetic_rgb=lim,
               raw_anchors={k:raw_anchor(k) for k in ['a400','a400_plus2','m6400']})
    (OUT/'live.json').write_text(json.dumps(saved,indent=2)+'\n')
    print(len(results),'archived samples,',n_idle,'zero simulation EV,',n_changed,'changed')
    for k,v in results.items():
        if v.get('sim_ev',0) or v.get('skipped'):
            print(k,v)
    print('max synthetic angle change in linear RGB plane',
          max(c['preview_hue_drift_deg'] for c in lim[1:]))


if __name__=='__main__':
    main()
