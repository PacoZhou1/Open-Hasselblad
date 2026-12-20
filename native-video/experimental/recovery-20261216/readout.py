"""Static feasibility screen only; no hardware operations."""
from pathlib import Path
import json,hashlib
R=Path(__file__).resolve().parents[3]
p=R/'research/full-fov-pipeline/mode-evidence.json'
rows=json.loads(p.read_text())['sensor_table']['rows']
out={}
for name,w,h,fps in [('8K_UHD',7680,4320,24),('8K_DCI',8192,4320,24),('5.8K',5828,4370,24),('5K',5120,2880,24),('5K_17_9',5120,2700,24),('DCI4K',4096,2160,24)]:
    modes=[]
    for r in rows:
        if any(a<w or b<h for a,b in [r['active_size'],r['interface_size_candidate']]):continue
        x=r['xhs_min_candidate'];y=r['xvs_min_candidate'];rate=72e6/x/y
        modes.append(dict(row=r['driver_table_index'],name=r['name'],active=r['active_size'],transport=r['interface_size_candidate'],
                          xhs=x,xvs=y,max_fps=round(rate,3),max_at_crop_without_blanking=round(72e6/x/h,3)))
    out[name]=dict(size=[w,h],goal=fps,count=len(modes),time_possible=[v['row'] for v in modes if v['max_fps']>=fps],
                   min_gb_s=round(w*h*2*fps*1e-9,4),best=max(modes,key=lambda m:m['max_fps']))
print('driver rows',len(rows))
for k,v in out.items(): print(k,v['count'],v['time_possible'],v['best']['max_fps'])
result=dict(table_sha=hashlib.sha256(p.read_bytes()).hexdigest(),scope='static 72 MHz timing bounds; not validated readout dimensions, CFA, encoder or usable frame rates',drivers=len(rows),results=out)
(R/'local-verification/recovery-20261216/readout.json').write_text(json.dumps(result,indent=2)+'\n')
