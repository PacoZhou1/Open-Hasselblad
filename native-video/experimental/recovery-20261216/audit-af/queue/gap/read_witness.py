"""Read only local diagnostic receipts. Durations indicate overlap, not cause."""
import json
from pathlib import Path
import sys
from candidate import EXP
sys.path.insert(0,str(EXP/'next-20261215'))
from continuity import extend_ids

KINDS=['outside','raw_original','colour_own','colour_original','disk']


def parse(path,head):
    *lines,footer=path.read_text().splitlines()
    tag,*rest=footer.split()
    pid,clip,start,n,active,pending,overflow=map(int,rest)
    assert tag=='QG1' and n==len(lines)
    assert (pid,clip,start)==(head['pid'],head['clip'],head['clip_begin_mono_ns'])
    events=[]
    for line in lines:
        k,frame,tid,aux,a,b,cpu=map(int,line.split())
        assert 0<=k<len(KINDS) and tid>0 and start<=a<b
        assert b-a>=[25,8,8,8,30][k]*1000000
        assert (frame>0 if k<=1 else frame==0)
        assert (0<aux<=8*1024**2 if k==4 else aux==0)
        events.append(dict(kind=KINDS[k],id=frame,tid=tid,bytes=aux,begin=a,end=b,cpu=cpu))
    return dict(active=active,pending=pending,overflow=overflow,events=events,
                complete=not (active or pending or overflow))

def overlap(event,others):
    rows=[]
    for row in others:
        if row['kind']=='outside': continue
        span=min(event['end'],row['end'])-max(event['begin'],row['begin'])
        if span>0:
            rows.append(dict(stage=row['kind'],same_thread=event['tid']==row['tid'],
                             native=row['id'],wall_ms=round((row['end']-row['begin'])/1e6,4),
                             overlap_ms=round(span/1e6,4),cpu_ms=row['cpu']/1e6 if row['cpu'] else None))
    return rows


def analyze(folder):
    h,*trace=map(json.loads,(folder/'frames.jsonl').read_text().splitlines())
    parsed=parse(folder/'g50-external.txt',h)
    ids=[r['native_id'] for r in trace]
    times=[r['source_us'] for r in trace]
    assert all(v['commit'] and v['callback_index']==i for i,v in enumerate(trace))
    if h['overflow']: extend_ids(folder/'g50-ids.bin',h,ids,times)
    assert h['reserved']==len(ids)==len(set(ids))
    ordinal={k:i for i,k in enumerate(ids)}
    matches=[]
    for ev in parsed['events']:
        if ev['kind']=='raw_original':
            assert ev['id'] in ordinal
        if ev['kind']!='outside':continue
        k=ordinal[ev['id']]
        assert k>0
        if k<len(trace):
            assert trace[k-1]['own_end_mono_ns']==ev['begin']
            assert trace[k]['arrival_mono_ns']==ev['end']
        matches.append(dict(before=ids[k-1],after=ids[k],gap_ms=(ev['end']-ev['begin'])/1e6,
            later_holes=[[ids[j],ids[j+1]] for j in range(k-1,min(k+10,len(ids)-1))
                         if ids[j+1]-ids[j]>1],overlap=overlap(ev,parsed['events'])))
    return dict(complete=parsed['complete'],pending=parsed['pending'],overflow=parsed['overflow'],
        active=parsed['active'],callback_count=len(ids),outside=matches,total_events=len(parsed['events']))


if __name__=='__main__':
    print(json.dumps(analyze(Path(sys.argv[1])),indent=2))
