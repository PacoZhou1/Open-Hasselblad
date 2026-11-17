from pathlib import Path
import json,subprocess
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
base=json.loads((ROOT/'native-video/experimental/prr-metadata-20261116c/build-receipt.json').read_text())
cc=base['guard_commands'][0].copy();cc[-3]=str(HERE/'motion_probe.c');cc[-1]=str(HERE/'motion_probe.o')
ld=base['guard_commands'][1].copy()
ld=[s for s in ld if not s.endswith('.o')]
ld.insert(ld.index('-Wl,--allow-shlib-undefined')+1,str(HERE/'motion_probe.o'))
ld[-1]=str(HERE/'libx2v_motion_probe_20261117.so')
for cmd in (cc,ld):
    p=subprocess.run(cmd,capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stdout+p.stderr)
(HERE/'probe-build.json').write_text(json.dumps({'commands':[cc,ld],'scope':'Temporary native callback probe; no ISP or motor calls'},indent=2)+'\n')
print(ld[-1])
