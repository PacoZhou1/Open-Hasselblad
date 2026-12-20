"""Read partial native C8+ logs by PID and display lease, never by frame serial."""
import argparse,json,re
from pathlib import Path

HERE=Path(__file__).resolve().parent
E=HERE.parents[5]/'local-verification/recovery-20261216'
OUT=E/'audit-hdr/stream/motion'
RECORD=re.compile(r'^\d\d-\d\d \d\d:\d\d:\d\d\.\d+\s+(\d+)\s+\d+\s+[A-Z]\s+camera-gui:.*?'
                  r'X2V_(HDR_MOTION|[A-Z]\d+_WINDOW) (\{.*\})$')


def read(folder):
    groups={}
    seen=set()
    for file in sorted(folder.glob('*.log')):
        for n,line in enumerate(file.open(errors='replace'),1):
            m=RECORD.match(line)
            if not m:continue
            try:data=json.loads(m[3])
            except json.JSONDecodeError:continue
            if not data.get('epoch') or not data.get('t'):continue
            tag=(m[1],m[2],m[3])
            if tag in seen:continue
            seen.add(tag)
            group=groups.setdefault((int(m[1]),data['epoch']),[])
            group.append(dict(data,file=file.name,line=n,topic=m[2]))
    result=[]
    for (pid,epoch),rows in groups.items():
        rows.sort(key=lambda v:v['t'])
        motion=[x for x in rows if x['topic']=='HDR_MOTION']
        if not motion:continue
        samples=[]
        for a,b in zip(motion,motion[1:]):
            if a['phase']!='playing' or b['phase']!='playing' or a['event']!='present' or b['event']!='present':
                continue
            dt=b['t']-a['t'];df=b['submitted']-a['submitted']
            if dt<=0 or df<0:continue
            samples.append(dict(start=a['frame'],end=b['frame'],span_ms=dt,
                submitted=df,received=b['received']-a['received'],observed_per_s=round(df*1000/dt,2)))
        current=motion[-1]
        summary=dict(pid=pid,epoch=epoch,request_seen=any(x['event']=='request' for x in rows),
            release_seen=any(x['event']=='release-request' for x in rows),
            restored_seen=any(x['event']=='restored' for x in rows),complete=any(
                x['event']=='retired' for x in motion),
            cumulative_at_last={k:current[k] for k in ('received','loaded','submitted','stale','swaps')},
            samples=samples)
        result.append(dict(summary=summary,events=rows))
    return result


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('name')
    name=parser.parse_args().name
    assert re.fullmatch(r'20\d{6}[a-z]\d+',name)
    data=read(E/name)
    if data:
        OUT.mkdir(parents=True,exist_ok=True)
        report=dict(scope='Only saved GUI log lines. Counts cover observed surface callbacks. Partial interval samples are neither native decoded frame IDs nor panel measurements.',leases=data)
        (OUT/f'{name}-timeline.json').write_text(json.dumps(report,indent=2)+'\n')
        for d in data: print(d['summary'])
    else:print('No native X2V_HDR_MOTION records in supplied logs')
