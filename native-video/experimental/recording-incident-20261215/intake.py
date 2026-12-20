"""Bound intake relative to real accepted events, not mechanical travel or shutter opening.
Input is from a single boot with no observed wall-clock steps. These are estimates:
the sandwich covers wall-clock reading uncertainty, not arbitrary later time changes.
"""
from pathlib import Path
import json
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215'
read=lambda p:json.loads(p.read_text())
def run():
    a=read(J/'z/launch-anchor.json')
    assert a['boot']==read(J/'t/acceptance/before-device.json')['boot']
    # /proc/uptime truncates fractional centiseconds. CLOCK_MONOTONIC omits
    # suspend; BOOTTIME minus MONOTONIC never decreases within this boot.
    # The receiver wrote its monotonic tick before the uptime observation.
    lag=min(u+.010-m/1000 for m,u in a['pairs'])
    assert 0<=lag<.2
    lower=min(t0-u-.01 for t0,u,t1 in a['sandwich'])
    upper=max(t1-u for t0,u,t1 in a['sandwich'])+lag
    assert 0<upper-lower<.25
    result={'scope':'Estimated seconds, stable RTC assumed within one boot; receipt counter records the first accepted RAW callback, not sensor exposure, display scanout or durable disk write.',
            'upper_suspend_ms':round(lag*1000,2),'samples':{}}
    for label,path in [('14h','compare-14h/physical'),('T','t/body'),('Z','z/body')]:
        d=J/path
        if not (d/'screen.json').exists() and label=='Z':continue
        ui=read(d/'screen.json')
        rows=ui['events']
        h,*fr=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
        m=read(d/'meta.json')
        assert all(r['commit']==1 and r['prepare_rc']==0 for r in fr)
        assert not h['coverage_partial'] and h['committed']==len(fr)==m['frames']==m['seen']
        assert h['recording_disable_after_ns']<min(tick for tick,u in a['pairs'])*1e6
        press,stop=[r['t']/1000 for r in rows if r['e']=='shutter' and r['d']['accepted'] and r['d']['source']=='forwarded']
        red=next(r['t']/1000 for r in rows if r['e']=='badge' and r['d']['text'].startswith('REC') and press<=r['t']/1000<stop)
        onset=fr[0]['arrival_mono_ns']/1e9
        assert lower+onset>press and upper+onset<red
        def estimates(t):return [round(t+lower-press,3),round(t+upper-press,3)]
        frames=[r['arrival_mono_ns']/1e9 for r in fr]
        result['samples'][label]={'fps':m['fps'],'file_frames':m['frames'],
           'first_callback_after_accepted_s':estimates(onset),'REC_badge_after_accepted_s':round(red-press,3),
           'callbacks_before_badge':[sum(t+off<red for t in frames) for off in (upper,lower)],
           'end_of_capture_after_stop_press_s':[round(h['recording_disable_after_ns']/1e9+off-stop,3) for off in (lower,upper)]}
    (HERE/'intake.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['samples'])
if __name__=='__main__':run()
