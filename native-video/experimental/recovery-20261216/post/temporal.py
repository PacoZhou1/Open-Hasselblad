"""Measure common-mode frame steps, not local motion or optical panel response."""
from pathlib import Path
import json,hashlib,subprocess
import numpy as np
out=Path(__file__).resolve().parents[4]/'local-verification/recovery-20261216/afternoon/screening'
src=json.loads((out/'sources.json').read_text())
mov=out/'X2V-AB-HLG.mov'
assert hashlib.sha256(mov.read_bytes()).hexdigest()==src['files'][mov.name]
w,h=972,728
report={}
with subprocess.Popen(['ffmpeg','-v','error','-nostdin','-i',mov,'-map','0:v:0','-c:v','rawvideo',
        '-f','rawvideo','-pix_fmt','yuv420p10le','pipe:1'],stdout=subprocess.PIPE) as p:
    for x in src['frames']:
        data=p.stdout.read(6*h*w)
        assert len(data)==6*h*w
        y=np.frombuffer(data,'<u2',h*2*w).reshape(h,2*w)
        a,b=np.hsplit(y.astype('int16'),2)
        r=report.setdefault(x['source'],dict(ids=[],global_shift=[],bright_fraction=[],gains=[]))
        d=(b-a)[8:-8,8:-8]
        r['ids'].append(x['frame'])
        r['gains'].append(x['gain_mean'])
        if len(r['ids'])>1:
            delta=d-prev
            r['global_shift'].append(float(np.median(delta)))
            r['bright_fraction'].append(max(float((delta>=24).mean()),float((delta<=-24).mean())))
        prev=d
    assert p.stdout.read(1)==b'' and p.wait()==0
assert list(report)==src['timeline'] and len(report)==4
for name,r in report.items():
    assert len(r['ids'])==90 and np.all(np.diff(r['ids'])==1)
    print(name,'pairs',len(r['global_shift']),'max global step',np.max(np.abs(r['global_shift'])),
          'max area same sign >=24/876',round(max(r['bright_fraction']),5))
(out/'temporal.json').write_text(json.dumps(dict(
  metric='Per pixel 10-bit Y right minus left, successive frame difference, ignore 8px border on both halves. No cuts. Not optical luminance.',
  source=src['files'][mov.name],results=report),indent=2)+'\n')
