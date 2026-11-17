#!/usr/bin/env python3
"""Build new observer with the 11g Android recipe; no device actions."""
from pathlib import Path
import hashlib
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
OLD=ROOT/'native-video/experimental/x2v-touch-tracking-20261110/click-integration/handoff-a-observer/observer-g'
receipt=json.loads((OLD/'build-receipt.json').read_text())
old_source=str(OLD/'vot_native_observer_g.c');old_obj=str(OLD/'vot_native_observer_g.o')
new_source=str(HERE/'vot_native_observer_review.c');new_obj=str(HERE/'vot_native_observer_review.o')
new_output=str(HERE/'libx2v_vot_observer_afreview_20261117.so')
commands=[]
for index,original in enumerate(receipt['commands']):
    cmd=[]
    for item in original:
        if item==old_source:item=new_source
        elif item==old_obj:item=new_obj
        elif item==receipt['artifact']:item=new_output
        elif item.startswith('-Wl,--version-script='):item='-Wl,--version-script='+str(HERE/'versions.map')
        cmd.append(item)
    if index==0:
        i=cmd.index('-c');cmd[i:i]=['-I',str(HERE)]
    completed=subprocess.run(cmd,text=True,capture_output=True)
    commands.append({'argv':cmd,'exit_code':completed.returncode,'stdout':completed.stdout,'stderr':completed.stderr})
    if completed.returncode:
        (HERE/'observer-build.json').write_text(json.dumps({'passed':False,'commands':commands},indent=2)+'\n')
        raise SystemExit(completed.returncode)
artifact=Path(new_output)
result={'passed':True,'base_sha256':receipt['sha256'],'artifact':str(artifact),
        'sha256':hashlib.sha256(artifact.read_bytes()).hexdigest(),'bytes':artifact.stat().st_size,
        'commands':commands,'camera_or_usb_used':False}
(HERE/'observer-build.json').write_text(json.dumps(result,indent=2)+'\n')
print('Built',artifact.name,'sha256',result['sha256'])
