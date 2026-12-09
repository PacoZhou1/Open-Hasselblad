"""Assemble isolated 20261118r files; does not connect to the camera."""
import hashlib, json, shutil, subprocess, sys, tarfile
from pathlib import Path

BASE = Path(__file__).resolve().parents[3]
prepared, out = map(Path, sys.argv[1:])
assert prepared.is_dir() and not out.exists()
out.mkdir(parents=True)
payload = out/'payload'
gui_path = '/blackbox/x2v-native-20261011/gui-tracking-20261118r'
r_base = '/blackbox/x2v-shotpreview-20261118r'
loader_path = '/system/lib64/libx2v_gui_motion_20261118r.so'
stub_path = '/system/etc/x2v/x2v_video_supervisor_20261118r.sh'
boot_path = '/system/etc/x2v/x2v_product_boot_20261118r.sh'
def target(path):
    p = payload/path.lstrip('/')
    p.parent.mkdir(parents=True, exist_ok=True)
    return p
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def write(path, val):
    p = target(path)
    if isinstance(val, str): p.write_text(val)
    else: p.write_bytes(val)
    return p
def change(text, old, new):
    if text.count(old)!=1: raise ValueError(old)
    return text.replace(old,new,1)

q_release = BASE/'releases/x2v-20261117q-dynamicrows'
parent = BASE/'releases/x2v-20261117h-histogram-candidate'
old_loader = parent/'files/system/lib64/libx2v_gui_motion_20261117h.so'
names = 'gui-tracking-20261117s', 'gui-tracking-20261118r'
a,b = [n.encode('utf-16-le') for n in names]
raw = old_loader.read_bytes()
assert len(a)==len(b) and raw.count(a)==1
loader = write(loader_path,raw.replace(a,b))
assert loader.read_bytes().replace(b,a)==raw
for p in (prepared/'gui').rglob('*'):
    if p.is_file(): write(gui_path+'/'+p.relative_to(prepared/'gui').as_posix(),p.read_bytes())
sess = write(r_base+'/session_r.sh',(prepared/'session_q.sh').read_bytes())
s=(prepared/'supervisor_q.sh').read_text()
for old,new in [
 ('/blackbox/x2v-dynamicrows-20261117q/session_q.sh',r_base+'/session_r.sh'),
 ('/system/lib64/libx2v_gui_motion_20261117h.so',loader_path),
 ('LOADER_SHA='+sha(old_loader),'LOADER_SHA='+sha(loader)),
 names,
]: s=change(s,old,new)
sup=write(r_base+'/supervisor_r.sh',s)
checks = [sess,sup,loader]
for f in ('main.qml','X2VLiveViewImage.qml','ModeTransitionGate.js'):
    checks.append(payload/(gui_path.lstrip('/')+'/'+f))
check_lines=''.join(f'{sha(p)}  /{p.relative_to(payload)}\n' for p in checks)
stub=write(stub_path,"#!/system/bin/sh\nset -eu\n"
           "sha256sum -c - >/dev/null 2>&1 <<'X2V_R_FILES'\n"+check_lines+
           "X2V_R_FILES\nexec /system/bin/sh "+r_base+"/supervisor_r.sh\n")
boot = write(boot_path,
    change((q_release/'files/system/etc/x2v/x2v_product_boot_20261117q.sh').read_text(),
           'x2v_video_supervisor_20261117q.sh','x2v_video_supervisor_20261118r.sh'))
for p in (sess,sup,stub,boot): subprocess.run(['sh','-n',str(p)],check=True)
files={str('/'+p.relative_to(payload).as_posix()):{'sha256':sha(p),'bytes':p.stat().st_size}
       for p in sorted(payload.rglob('*')) if p.is_file()}
(out/'manifest.json').write_text(json.dumps({'version':'20261118r','files':files,'boot':boot_path,
   'previous_boot':'/system/etc/x2v/x2v_product_boot_20261117q.sh'},indent=2)+'\n')
(out/'payload.sha').write_text(''.join(f"{v['sha256']}  payload{n}\n" for n,v in files.items()))
with tarfile.open(out/'x2v-20261118r-package.tar','w',format=tarfile.USTAR_FORMAT) as t:
    for n in files: t.add(payload/n.lstrip('/'),arcname='payload'+n)
    for n in ('manifest.json','payload.sha'): t.add(out/n,arcname=n)
print(len(files),'files',sum(v['bytes'] for v in files.values()),'bytes')
