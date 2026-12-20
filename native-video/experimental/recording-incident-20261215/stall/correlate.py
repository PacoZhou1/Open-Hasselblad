"""Join slow writes, actual harvest waits and admission misses in the same capture.
Truncation or missing telemetry is explicitly unknown, never a zero-miss result.
"""
from pathlib import Path
import json
def require(ok,reason):
    if not ok:raise ValueError(reason)
def fields(line,n):
    nums=list(map(int,line.split()))
    require(len(nums)==n,'field count')
    return nums
def read(d):
    head,*rest=(d/'writer-stalls.txt').read_text().splitlines()
    require(head.startswith('X2V_STALL1 '),'schema')
    pid,clip,start,end,capacity=fields(head[11:],5)
    h,*rows=map(json.loads,(d/'frames.jsonl').read_text().splitlines())
    require((pid,clip,start,end)==tuple(h[k] for k in ('pid','clip','recording_enable_before_ns','recording_disable_after_ns')),'stale take')
    require(0<start<end and pid>1 and clip>=1 and 0<capacity<(1<<31),'clock/identity/capacity')
    require(len(rows)==h['committed'],'invalid frame evidence')
    all_events={}
    overflow={}
    for kind in 'WBF':
        require(rest and rest[0].startswith(kind+' '),'missing '+kind)
        total,n=fields(rest.pop(0)[2:],2)
        require(0<=n<=96 and min(total,96)==n and len(rest)>n,'bounds')
        overflow[kind]=total-n
        events=[]
        for _ in range(n):
            a,b,q0,q1,size,number,err=fields(rest.pop(0),7)
            require(a>0 and b>=a and 0<=min(q0,q1)<=max(q0,q1)<=capacity and 0<=size<=capacity,'bad interval')
            events.append(dict(start=a,end=b,queued=q0,on_return=q1,bytes=size,frame=number,error=err))
        all_events[kind]=events
    require(rest==['END'],'truncated or trailing data')
    return h,rows,all_events,overflow

def audit(d):
    hdr,rows,ev,overflow=read(d)
    meta=json.loads((d/'meta.json').read_text())
    require(hdr['reserved']==meta['seen'] and meta['fps']==hdr['fps'],'inconsistent recording')
    require(meta['dropped']==len(ev['F'])+overflow['F'],'missing failure evidence')
    def overlaps(x,y):
        return x['start']<y['end'] and y['start']<x['end']
    def shared_window(x,y,z):
        return max(a['start'] for a in (x,y,z))<min(a['end'] for a in (x,y,z))
    joins=[]
    for f in ev['F']:
        details=[r for r in rows if r['native_id']==f['frame'] and r['arrival_mono_ns']==f['start']]
        if f['error']>=1:
            if details:
                require(len(details)==1 and details[0]['prepare_rc']==f['error'],'wrong admission failure')
            else:require(hdr['coverage_partial'],'unmatched admission failure')
        joins.append(dict(frame=f['frame'],rc=f['error'],
          t_ms=round((f['start']-hdr['recording_enable_before_ns'])/1e6,3),
          during_write=any(overlaps(f,w) for w in ev['W']),
          waiting_encoder=any(overlaps(f,b) for b in ev['B']),
          concurrent=any(shared_window(f,w,b) for w in ev['W'] for b in ev['B'])))
    incomplete=any(overflow.values()) or hdr['coverage_partial']
    return dict(scope='same-clock overlap; association is not proof of causation',
                complete=not incomplete,omitted=overflow,frames=meta['seen'],slow_writes=len(ev['W']),
                waits=len(ev['B']),observed_misses=len(joins),concurrent=sum(x['concurrent'] for x in joins),
                failures=joins)
if __name__=='__main__':
    import sys
    print(json.dumps(audit(Path(sys.argv[1])),indent=2))
