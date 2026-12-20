"""Locate stock helper exits relative to recording controls using one boot only.
Tombstone mtime is a lower-precision proxy for the end of crash reporting.
Nothing in this test sends commands or changes init services.
"""
from pathlib import Path
import json,re
HERE=Path(__file__).resolve().parent
J=HERE.parents[2]/'local-verification/recording-incident-20261215'
read=lambda p:json.loads(p.read_text())
def windows():
    boot=read(J/'y/acceptance/before-device.json')['boot']
    rows=[]
    for tag in 'vwxy':
        d=J/tag/'acceptance'
        assert read(d/'before-device.json')['boot']==boot
        events=[(float(line.split()[0]),line.split(' ',1)[1]) for line in (d/'qa-events').read_text().splitlines()]
        for i,(t,label) in enumerate(events):
            if not label.startswith('up '):continue
            rate=label.split()[1]
            assert events[i-1][1]=='video_on' and events[i+1][1]=='start' and events[i+3][1]=='stop'
            assert events[i+4][1]=='saved '+rate and events[i+5][1]=='video_off' and events[i+6][1]=='restored '+rate
            lines=(d/rate/'session').read_text().splitlines()
            src,=[float(r.split()[0]) for r in lines if ' owned_service ' in r]
            for a,b,step in [(-1,0,'enter'),(0,1,'idle'),(1,4,'record_or_save'),(4,5,'review'),(5,6,'exit')]:
                rows.append((events[i+a][0],events[i+b][0],tag,rate,step,src))
    return boot,rows
def run():
    boot,intervals=windows()
    links=[]
    samples=read(J/'y/clock-anchor.json')
    assert samples['boot']==boot
    # Read the wall clock on either side of /proc/uptime. Preserve quantization.
    clocks=samples['sandwich']
    lo=min(a-b-.01 for a,b,c in clocks)
    hi=max(c-b for a,b,c in clocks)
    assert hi-lo<.18
    raw=(J/'y/aux-crashes.log').read_text().splitlines()
    assert len(raw)%3==0
    for i in range(0,len(raw),3):
        m,owner,cb=raw[i:i+3]
        assert '>>> /system/bin/camera-test <<<' in owner and 'DBusProxy::onGetAllFinished' in cb
        tick=int(m.split()[-1]);start=tick-hi;end=tick+1-lo
        bounds=[r for r in intervals if r[0]<=start<=end<r[1]]
        if not bounds:continue
        (t,u,tag,rate,step,source),=bounds
        item=dict(trial=tag.upper(),rate=int(rate),phase=step,
            file_stamp_after_action_s=[round(start-t,2),round(end-t,2)])
        if step=='enter': item['file_stamp_after_source_pid_s']=[round(start-source,2),round(end-source,2)]
        links.append(item)
    result=dict(scope='Stock camera-test / DBusProxy::onGetAllFinished; rotating files, timestamps not exact fault times. Comparisons assume stable wall clock within this boot. No inferred rate or causation.',
        available=len(raw)//3,inside_rehearsals=len(links),samples=sorted(links,key=lambda o:(o['trial'],o['rate'],o['phase'])))
    (HERE/'helper-window.json').write_text(json.dumps(result,indent=2)+'\n')
    print(result['available'],len(links),[r['phase'] for r in links])
if __name__=='__main__':run()
