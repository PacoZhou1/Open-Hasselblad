"""Summarize operator-saved C2+ device logs, excluding host fixtures and duplicates."""
import argparse
import datetime
import json
from pathlib import Path
import re

HERE=Path(__file__).resolve().parent
E=HERE.parents[4]/'local-verification/recovery-20261216'
OUT=E/'audit-hdr/stream'
NATIVE=re.compile(r'^(\d\d-\d\d \d\d:\d\d:\d\d\.\d+)\s+(\d+)\s+\d+\s+\w\s+camera-gui:\s+.*?'
                  r'X2V_(?:[A-Z]\d+_(WINDOW|ASSETS|SWAP|GRAB|READ)|HDR_(REFRESH))\s+(.+)$')

def extract(folder):
    events=[];seen=set()
    for path in sorted(folder.glob('*.log')):
        for n,line in enumerate(path.open(errors='replace'),1):
            match=NATIVE.match(line)
            if not match or line in seen:continue
            seen.add(line)
            ts,pid,kind,refresh,data=match.groups()
            t=datetime.datetime.strptime('2026-'+ts,'%Y-%m-%d %H:%M:%S.%f')
            if data.startswith('{'):
                try:data=json.loads(data)
                except json.JSONDecodeError:continue
            elif kind in ('GRAB','READ'):
                k=data.split()
                if len(k)!=2 or not k[0].isdigit():continue
                data=dict(serial=int(k[0]),ok=k[1]=='true')
            else:continue
            events.append((t,int(pid),kind or refresh,data,path.name,n))
    groups={};known={}
    for t,pid,topic,d,file,n in sorted(events,key=lambda r:r[0]):
        epoch=d.get('epoch',0)
        serial=d.get('serial',0)
        if epoch and serial:known[pid,epoch]=serial
        if not serial:serial=known.get((pid,epoch),0)
        if not serial: continue
        key=(pid,serial)
        row=groups.setdefault(key,dict(pid=pid,serial=serial,events=[]))
        if d.get('frame',-1)>=0:row['frame']=d['frame']
        event=d.get('event',topic.lower())
        if topic=='ASSETS' and event=='change':
            if not d.get('imagesOK'):continue
            event='assets'
        selected={k:d[k] for k in ('ready','requested','headroom','owned','wanted','lut','base','gain',
                 'retained','swaps','hostFocus','ok','showing','suspended','browseActive','browseReady',
                 'restoredSwaps','weight','elapsed') if k in d}
        row['events'].append(dict(at=t.isoformat(timespec='milliseconds'),
            file=file,line=n,t=d.get('t'),topic=topic,event=event,**selected))
    for row in groups.values():
        events=row['events']
        find=lambda kind:next((e for e in events if e['event']==kind),None)
        def between(a,b):
            first,last=find(a),find(b)
            if first and last and first['t'] and last['t']:return last['t']-first['t']
        leave=next((e['event'] for e in events if e['event'].startswith('leave-')),None)
        row['summary']=dict(qt_swapped=bool(find('first-swap') or find('initial-swap')),
            first_ms=between('request','first-swap'),refresh_ms=between('retain','updated-swap'),
            first_to_new_ms=between('first-swap','updated-swap'),exit=leave,
            held_after_first_ms=between('first-swap',leave),request_to_exit_ms=between('request',leave),
            drain_ms=between('release-request','restored'),reload_ms=between('restored','restore-loaded'),
            readback=any(e.get('ok') and e['event']=='read' for e in events))
    return dict(scope='Saved Qt window logs only; partial windows, swaps are not Weston confirmation or a physical panel measurement.',
                cases=list(groups.values()))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('version',nargs='+')
    for name in parser.parse_args().version:
        assert re.fullmatch('20261216[a-z][0-9]+',name)
        data=extract(E/name)
        if not data['cases']:continue
        OUT.mkdir(parents=True,exist_ok=True)
        (OUT/('native-'+name+'.json')).write_text(json.dumps(data,indent=2)+'\n')
        for item in data['cases']:
            print(name,item['pid'],item['serial'],item.get('frame'),item['summary'])
