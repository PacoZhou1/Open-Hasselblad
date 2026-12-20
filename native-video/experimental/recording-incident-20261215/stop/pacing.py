"""Measure real commands using only each take's device uptime log.
No absolute wall/monotonic translations. Do not substitute for physical inputs.
"""
from pathlib import Path
from decimal import Decimal
from statistics import median
import json
HERE=Path(__file__).resolve().parent
J=HERE.parents[3]/'local-verification/recording-incident-20261215'
def ticks(t):return int(Decimal(t)*1000)
def one(tag,n):
    d=J/tag/'acceptance'
    x=d/str(n)
    qa=[row.split(' ',1) for row in (d/'qa-events').read_text().splitlines()]
    up,=[i for i,(_,k) in enumerate(qa) if k=='up '+str(n)]
    (start,a),(_,_),(stop,b),(saved,c)=qa[up+1:up+5]
    assert (a,b,c)==('start','stop','saved '+str(n))
    rows=(x/'session').read_text().splitlines()
    def when(k):
        t,=[ticks(r.split()[0]) for r in rows if r.partition(' ')[2].split(' ')[0]==k]
        return t
    r=when('stop_route')
    s=when('stop_command')
    e=when('stop_ack')
    a=when('record_guard_pass')
    q=when('record_command')
    b=when('record_ack')
    assert ticks(start)<=a<=q<=b<ticks(stop)<=r<=s<=e<=ticks(saved)
    stats=json.loads((x/'meta.json').read_text())
    with (x/'frames.jsonl').open() as f:
        h=json.loads(next(f))
        frm=[json.loads(line) for line in f]
    assert h['committed']==len(frm) and h['fps']==n and not h['coverage_partial']
    return dict(rate=n,frames=stats['frames'],source_span=frm[-1]['native_id']-frm[0]['native_id']+1,
        start_to_guard_pass=a-ticks(start),guard_to_start_notice=q-a,start_notice_to_ack=b-q,
        start_to_ack=b-ticks(start),stop_to_route=r-ticks(stop),route_to_stop_notice=s-r,
        stop_notice_to_ack=e-s,stop_to_ack=e-ticks(stop),ack_to_saved=ticks(saved)-e,
        stop_to_saved=ticks(saved)-ticks(stop))
def run():
    tags=[t for t in ('t','v','w','x','y','z') if (J/t/'acceptance/30/meta.json').exists()]
    cases={n:[one(n,f) for f in (24,25,30)] for n in tags}
    medians={n:{k:median([r[k] for r in runs]) for k in runs[0].keys() if k not in ('frames','source_span','rate')} for n,runs in cases.items()}
    for k in ('start_to_ack','route_to_stop_notice','stop_to_ack','stop_to_saved'):
        print(k,[medians[tag][k] for tag in tags])
    (HERE/'pacing.json').write_text(json.dumps(dict(
        scope='Three device trials per build, one per rate. Uptime ms. stop_notice denotes the log after atomic publication. ack precedes the outer saved status. No physical-press time inference.',median=medians,runs=cases),indent=2)+'\n')
if __name__=='__main__':run()
