"""Pre-encoder tile analysis. Operates offline on files produced by a separate acquisition.

The report deliberately has null DR fields until a measured black, stable midrange,
high plateau, and SNR1/2-bracketing samples from the same setup exist. No curve fitting
to scene content, no gains inferred from the still UI. See README for input contract.
"""
import argparse
import json
import math
from pathlib import Path

import numpy as np

from candidate import OUT, check, h

N = 192
SETTINGS = ((17,24),(17,25),(18,30),(20,50))
CHANNELS = ('R','G1','G2','B')
ALL_TOP = h(b'\xf0\xff'*(N*N))


def validate(manifest):
    """One run = a single mode, exposure-speed series with locked ISO and aperture."""
    check(manifest['schema']=='x2v-dr-v1' and manifest['stage']=='source_le16_lshift4'
          and manifest['origin_xy']==[1864,1392] and manifest['side']==N, 'tile shape/stage')
    check(manifest.get('stable_light_confirmed') is True, 'flat light not confirmed')
    check(manifest.get('unprocessed') is True, 'cannot measure sensor after processing')
    levels=manifest['levels']
    check(levels and levels[0]['kind']=='dark' and levels[-1]['kind']=='dark', 'dark endpoints')
    first=levels[0]['frames'][0]
    settings=('mode','fps','video_iso','analog','sensor_dgain','f_number')
    check((first['mode'],first['fps']) in SETTINGS, 'unrecognized transport')
    check(all(math.isfinite(first[k]) and first[k]>0 for k in settings), 'invalid mode/gain')
    files=set()
    digests=set()
    prev_seq=prev_ts=-1
    temperatures=[]
    schedule=[]
    for row in levels:
        check(row['kind'] in ('flat','dark'), 'kind')
        check(8<=len(row['frames'])<=64 and len(row['frames'])%2==0,'need 4-32 pairs')
        energy=[]
        stops=row.get('attenuation_ev',0)
        check(math.isfinite(stops) and stops>=0,'invalid attenuation')
        if stops:
            check(row.get('calibrated_neutral') is True, 'unmeasured ND invalid')
        for fr in row['frames']:
            check(all(fr[k]==first[k] for k in settings),'mode, gain, ISO or aperture changed')
            check(fr['seq']>prev_seq and fr['ts_us']>prev_ts,'duplicate or out-of-order frame')
            prev_seq,prev_ts=fr['seq'],fr['ts_us']
            check(fr['exposure_us']>0 and fr['exposure_us']<=1.001e6/fr['fps'],'frame integration')
            # At the digital ceiling a real sensor can return a constant tile,
            # not eight statistically independent estimates of luminance.
            constant_top = row['kind']=='flat' and fr['sha256']==ALL_TOP
            check(fr['file'] not in files and (constant_top or fr['sha256'] not in digests),
                  'duplicate sample')
            files.add(fr['file'])
            digests.add(fr['sha256'])
            if fr.get('temperature_c') is not None:
                check(math.isfinite(fr['temperature_c']), 'temperature')
                temperatures.append(fr['temperature_c'])
            energy.append(fr['exposure_us'] * 2.**(-stops))
        check(max(energy)<=1.002*min(energy) and min(energy)>0,'integration changed within level')
        schedule.append((row['kind'],float(np.median(energy))))
    if temperatures:
        check(max(temperatures)-min(temperatures)<=2.0,'more than 2 C drift')
    flats=[x for k,x in schedule if k=='flat']
    check(len(flats)>0 and all(y>x for x,y in zip(flats,flats[1:])), 'flat order')
    return schedule


def load(row, folder):
    stack=[]
    for frame in row['frames']:
        path=(folder/frame['file']).resolve()
        check(folder in path.parents and path.stat().st_size==N*N*2,'tile file')
        raw=path.read_bytes()
        check(h(raw)==frame['sha256'],'tile identity')
        a=np.frombuffer(raw,'<u2').reshape(N,N)
        check(not (a&15).any(),'not camera LE16 x16')
        stack.append(a)
    return np.stack(stack)


def measure(samples, phase):
    """Temporal noise is repeatability of each site, including frame drift.

    Report an additional SNR that counts fixed variation, but do not remove
    a hand-selected crop or pathological sites to manufacture a better number.
    """
    py,px=phase
    values=samples[:,py::6,px::2].astype('f8')
    per_frame=values.mean(axis=(1,2))
    per_site=values.mean(axis=0)
    side4=per_site.reshape(4,8,4,24).mean(axis=(1,3))
    tnoise=np.sqrt(values.var(axis=0,ddof=1).mean())
    # Per-pixel variance + nonuniformity of frame means, without double counting.
    fixed2=max(0.,per_site.var(ddof=1)-tnoise**2/len(values))
    return dict(mean=float(values.mean()),temporal=float(tnoise),combined=math.sqrt(tnoise**2+fixed2),
                frame_span=float(np.ptp(per_frame)),tile_span=float(np.ptp(side4)),
                source_ceiling_fraction=float((values==65520).mean()),
                over_software_white_fraction=float((values>=64688).mean()),
                samples=int(values.size))


def crossing(levels, threshold, field):
    """Return the measured bracket in exposure units. No dark extrapolation."""
    for a,b in zip(levels,levels[1:]):
        x,y=a[field],b[field]
        if math.isfinite(x) and math.isfinite(y) and x<=threshold<y:
            return (a['effective_us'],b['effective_us'])
    return None


def dark_issues(p):
    # Repeatable stray light can shift both bookends by the same amount.
    # Reject such fields; subtracting a smooth fitted surface would hide it.
    out=[]
    if p['tile_span']>max(16.,p['temporal']*.5):
        out.append('non-uniform dark field')
    if p.get('optical_black') is not None:
        if abs(p['mean']-p['optical_black'])>max(16.,p['temporal']*.5):
            out.append('dark response inconsistent with optical black')
    return out


def evaluate(records):
    """A conservative per-phase operational interval rather than an exact DR number."""
    failed=[]
    dark=[p for p in records if p['kind']=='dark']
    black=float(np.mean([p['mean'] for p in dark]))
    sigma=float(np.mean([p['temporal'] for p in dark]))
    empty=dict(black=black,temporal_dark_noise=sigma,issues=failed,points=[],
               snr1_ev=None,snr2_ev=None,conservative_snr2_ev=None,
               plateau_u16=None,last_linear_to_first_rolloff_us=None)
    if sigma<=0 or any(abs(p['mean']-black)>.5*sigma for p in dark):
        failed.append('unknown noise or dark pedestal drift')
        return empty
    failed.extend(sorted({issue for p in dark for issue in dark_issues(p)}))
    if failed:
        return empty
    f=[]
    for p in records:
        if p['kind']!='flat':
            continue
        if p['temporal']<=0 or p['combined']<=0:
            failed.append('zero dispersion: frozen frame or digital plateau')
            continue
        signal=p['mean']-black
        f.append(dict(**p,signal=signal,rate=signal/p['effective_us'],
                      snr=signal/p['temporal'],combined_snr=signal/p['combined']))
    empty['points']=f
    middle=[p for p in f if max(25*sigma,1800)<p['signal']<26000
            and p['over_software_white_fraction']<.001]
    if len(middle)<3 or middle[-1]['effective_us']<2*middle[0]['effective_us']:
        failed.append('insufficient flat levels in linear region')
        return empty
    slope=float(np.median([p['rate'] for p in middle]))
    if any(abs(p['rate']/slope-1)>.03 for p in middle):
        failed.append('nonlinear middle, flicker, or gain/ND drift')
    for p in f:
        if p['signal']>max(200,8*sigma):
            if p['frame_span']>.02*p['signal'] or p['tile_span']>.06*p['signal']:
                failed.append('unstable or non-uniform flat')
                break
    if not all(b['signal']-a['signal']>=-max(2*sigma,.005*a['signal']) for a,b in zip(f,f[1:])):
        failed.append('nonmonotone sample means')
    empty['linear_rate_u16_per_us']=slope
    # A complete digital plateau may have *zero* temporal variance. It is
    # evidence of clipping, not a valid noise or infinite SNR measurement.
    highlight=[dict(signal=p['mean']-black,effective_us=p['effective_us']) for p in records
               if p['kind']=='flat' and p['mean']-black>26000]
    if len(highlight)<3:
        failed.append('upper response not measured')
        return empty
    u,v=highlight[-2:]
    span=v['effective_us']/u['effective_us']
    if span<1.10 or abs(v['signal']/u['signal']-1)>.01 or v['signal']>slope*v['effective_us']*.94:
        failed.append('no measured saturation plateau')
        return empty
    empty['plateau_u16']=black+(u['signal']+v['signal'])/2
    # A deterministic high-end plateau alone does not invalidate the sweep.
    if all(p['mean']>=.98*empty['plateau_u16'] for p in records if p['kind']=='flat' and p['temporal']<=0):
        failed[:]=[m for m in failed if not m.startswith('zero dispersion')]
    # Report a conservative linear ceiling at the first ≥5% response deficit.
    prev=middle[-1]['effective_us']
    for p in highlight:
        if p['signal']/(slope*p['effective_us']) < .95:
            empty['last_linear_to_first_rolloff_us']=[prev,p['effective_us']]
            break
        prev=p['effective_us']
    if not empty['last_linear_to_first_rolloff_us']:
        failed.append('upper nonlinearity not bracketed')
    if failed:
        return empty
    for goal,field,key in [(1,'snr','snr1_ev'),(2,'snr','snr2_ev'),(2,'combined_snr','conservative_snr2_ev')]:
        floor=crossing(f,goal,field)
        if not floor:
            failed.append('missing low bracket '+key)
            continue
        cap=empty['last_linear_to_first_rolloff_us']
        if floor[1]>middle[0]['effective_us'] or floor[1]>=cap[0]:
            failed.append('floor not in low region '+key)
            continue
        empty[key]=[math.log2(cap[0]/floor[1]),math.log2(cap[1]/floor[0])]
    return empty


def run(manifest,folder):
    schedule=validate(manifest)
    phases={(y,x):[] for y in range(6) for x in range(2)}
    for row,(kind,energy) in zip(manifest['levels'],schedule):
        data=load(row,folder)
        ob=None
        if 'recording' in row:
            obs=[s['optical_black'] for s in row['recording']['rows']]
            check(len(obs)==len(data) and np.isfinite(obs).all(),'missing optical black')
            ob=float(np.mean(obs))
        for phase in phases:
            phases[phase].append(dict(kind=kind,effective_us=energy,optical_black=ob,**measure(data,phase)))
    result={}
    for phase,records in phases.items():
        y,x=phase
        result[f'y{y}x{x}']={'channel':CHANNELS[2*(y%2)+x], **evaluate(records)}
    return dict(scope='Pre-encoder source, temporal SNR and spatial-inclusive SNR; engineering intervals only.',
                definition='Exposure in measured ≤5% linear-response range relative to bracketed SNR crossing.',
                notes='The 12 phases are physically distinct. No pixel substitution or single best-phase camera rating.',
                phases=result)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('manifest',type=Path)
    args=parser.parse_args()
    file=args.manifest.resolve()
    output=run(json.loads(file.read_text()),file.parent)
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'sweep.json').write_text(json.dumps(output,indent=2,allow_nan=False)+'\n')
    for name,p in output['phases'].items():
        print(name,p['channel'],p['snr1_ev'],p['snr2_ev'],p['issues'])
