"""Inventory only: match this test's software trigger + frame receipt + footer.
Does not touch a volume, install any files, or inspect the user's gallery."""
from pathlib import Path
import sys,json,hashlib,re
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'field-20261215'))
from record_check import source_counts
E=HERE.parents[2]/'local-verification/recovery-20261216'
D=E/'device'
def read(p):return json.loads(p.read_text())
def inventory():
    requests=[]
    for p in sorted(D.glob('*.json')):
        x=read(p)
        if 'before' not in x or 'start' not in x or 'stop' not in x:continue
        r,s=x['start'],x['stop']
        if r.get('phase')!='recording' or s.get('phase')!='saved' or not r.get('source_pid'):continue
        if not all(re.fullmatch(r'\d{17,20}',str(f.get('command_id'))) for f in (r,s)):continue
        if r['source_pid']!=s['source_pid'] or r['command_id']==s['command_id']:continue
        requests.append((p.name,r,s))
    seen=set()
    for p in sorted(D.glob('20261216?*/50-*/clip')):
        d=p.parent
        if not (d/'tail').exists() or not (d/'saved').exists():continue
        clip=p.read_text().strip()
        if not re.fullmatch('/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_20261216_[0-9]{6}[.]mov',clip):continue
        h=json.loads((d/'frames.jsonl').read_text().splitlines()[0])
        m=read(d/'meta.json');s=read(d/'saved')
        if m['fps']!=50 or m['error']!=0 or s['written']!=m['frames']:continue
        if Path(s['last_clip']).name!=Path(clip).stem:continue
        summary=source_counts(d)
        if not summary['all_ids']:continue
        q=[f for f,r,t in requests if r['source_pid']==h['pid'] and t['frames']==m['frames']
           and abs(r['uptime']-h['clip_begin_mono_ns']/1e9)<6
           and abs(t['uptime']-h['recording_disable_after_ns']/1e9)<9]
        if len(q)!=1:continue
        assert clip not in seen
        seen.add(clip)
        yield dict(version=d.parent.name,tag=d.name,trigger=q[0],path=clip,
                   frames=m['frames'],seconds=m['duration'],bytes=int((d/'size').read_text()),
                   tail_sha256=hashlib.sha256((d/'tail').read_bytes()).hexdigest(),
                   metadata_sha256=hashlib.sha256((d/'meta.json').read_bytes().strip()).hexdigest())
if __name__=='__main__':
    a=list(inventory())
    (E/'auto-takes.json').write_text(json.dumps(a,indent=2)+'\n')
    print(len(a),round(sum(v['bytes'] for v in a)/1e9,3),'GB')
    print([v['version'][-2:]+'/'+v['tag'] for v in a])
