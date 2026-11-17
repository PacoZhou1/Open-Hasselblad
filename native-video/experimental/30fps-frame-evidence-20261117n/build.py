from pathlib import Path
import json, subprocess, hashlib, difflib
from elftools.elf.elffile import ELFFile
H=Path(__file__).resolve().parent; R=H.parents[2]
E=R/'local-verification/30fps-frame-evidence-20261117n'; E.mkdir(parents=True,exist_ok=True)
M=R/'native-video/experimental/30fps-slot-wait-20261117m'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
mr=json.loads((M/'candidate-receipt.json').read_text()); baseline=mr['outputs'][0]
assert sha(baseline['path'])==baseline['sha256']=='8cbb7a55b865ae8f194ffd504f3cdaa7130d401f5a02228c49cd522416f710ce'
cc=next(c.copy() for c in mr['commands'] if '-c' in c and c[-1]==str(M/'resident.o'))
ld=next(c.copy() for c in mr['commands'] if '-shared' in c)
inputs={p:sha(p) for p in ld if p.endswith('.o')}; commands=[]
def run(c,allowed=(0,)):
 c=list(map(str,c)); commands.append(c); p=subprocess.run(c,capture_output=True,text=True)
 if p.returncode not in allowed: raise RuntimeError(json.dumps(dict(command=c,rc=p.returncode,out=p.stdout,error=p.stderr)))
 return p
run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread',H/'test_frame_evidence.c','-o',E/'host-frame-evidence-tests'])
t=run([E/'host-frame-evidence-tests',E/'host-frame-evidence.jsonl']); (E/'host-tests.stdout.json').write_text(t.stdout); (E/'host-tests.stderr.txt').write_text(t.stderr)
host=json.loads(t.stdout); assert host['cases']==3 and host['exitcode']==0
rows=[json.loads(s) for s in (E/'host-frame-evidence.jsonl').read_text().splitlines()]
assert len(rows)==1025 and rows[0]['committed']==1024 and not rows[0]['coverage_partial']
assert all(r['commit']==1 and r['callback_index']==i for i,r in enumerate(rows[1:]))
partial=[json.loads(s) for s in (E/'host-frame-evidence.jsonl.partial').read_text().splitlines()]
assert len(partial)==1025 and partial[0]['used']==1024 and partial[0]['committed']==1023 and partial[0]['overflow']==17 and partial[0]['coverage_partial']
assert partial[-1]==dict(callback_index=1023,commit=0)
check=run(['git','diff','--no-index','--check',M/'resident.c',H/'resident.c'],allowed=(0,1)); assert not check.stdout and not check.stderr
patch=''.join(difflib.unified_diff((M/'resident.c').read_text().splitlines(True),(H/'resident.c').read_text().splitlines(True),fromfile='a/resident.c',tofile='b/resident.c'))
patch+=''.join(difflib.unified_diff([], (H/'frame_evidence.h').read_text().splitlines(True),fromfile='/dev/null',tofile='b/frame_evidence.h')); (H/'frame-evidence.patch').write_text(patch)
cc[cc.index('-c')+1]=str(H/'resident.c'); cc[-1]=str(H/'resident.o'); cc[cc.index('-c'):cc.index('-c')]=['-I',str(M)]; run(cc)
newld=[str(H/'resident.o') if x==str(M/'resident.o') else x for x in ld]; newld[-1]=str(H/'libx2v_vot30_frameevidence_20261117n.so'); run(newld)
assert all(sha(p)==s for p,s in inputs.items())
def inspect(p):
 with Path(p).open('rb') as f:
  e=ELFFile(f); req={}; vr=e.get_section_by_name('.gnu.version_r')
  if vr:
   for v,aux in vr.iter_versions():
    for a in aux: req[a['vna_other']]=(a.name,v.name)
  vs=e.get_section_by_name('.gnu.version'); symbols={}
  for i,s in enumerate(e.get_section_by_name('.dynsym').iter_symbols()):
   if not s.name: continue
   n=vs.get_symbol(i)['ndx'] if vs else None
   symbols[s.name]=dict(undefined=s['st_shndx']=='SHN_UNDEF',bind=s['st_info']['bind'],visibility=s['st_other']['visibility'],required_version=req.get(n&32767) if isinstance(n,int) else None)
  return symbols,[x.needed for x in e.get_section_by_name('.dynamic').iter_tags() if x.entry.d_tag=='DT_NEEDED']
a,an=inspect(baseline['path']); b,bn=inspect(newld[-1]); au={n:s for n,s in a.items() if s['undefined']}; bu={n:s for n,s in b.items() if s['undefined']}
assert au==bu and an==bn
assert {n for n,s in a.items() if not s['undefined']}=={n for n,s in b.items() if not s['undefined']}
assert not any('__isoc' in n or n=='__errno_location' for n in b)
abi=dict(UND=len(bu),added=[],removed=[],import_names_bindings_versions_unchanged=True,DT_NEEDED_unchanged=True,exports_unchanged=True,no_full_firmware_closure_repeated=True)
(E/'abi-delta.json').write_text(json.dumps(abi,indent=2)+'\n')
out=dict(fps=30,path=newld[-1],sha256=sha(newld[-1]),bytes=Path(newld[-1]).stat().st_size)
r=dict(scope='30fps PRR bounded scalar callback evidence only; l FF callback and m slot wait/histogram unchanged',outputs=[out],baseline=baseline,sources={str(H/n):sha(H/n) for n in ['resident.c','frame_evidence.h','test_frame_evidence.c','build.py']},patch=dict(path=str(H/'frame-evidence.patch'),sha256=sha(H/'frame-evidence.patch')),recompiled=[cc[-1]],reused_objects={p:s for p,s in inputs.items() if p!=str(M/'resident.o')},commands=commands,build_exitcode=0,host_test=dict(**host,sanitizers='ASAN+UBSAN',source_sha256=sha(H/'test_frame_evidence.c'),helper_sha256=sha(H/'frame_evidence.h'),binary_sha256=sha(E/'host-frame-evidence-tests'),host_only=True,jsonl_records=1024),abi=dict(path=str(E/'abi-delta.json'),sha256=sha(E/'abi-delta.json')),l_callback_reused=True,histogram_objects_reused=True,m_slot_wait_source_reused=True,trace=dict(path='/tmp/x2v-live/frame-evidence.jsonl',capacity=1024,record_bytes=48,storage_bytes=host['storage_bytes'],overflow='no overwrite; overflow counted',export='after recording=0 and in_flight drain; before finish_clip; overwritten next completed PRR take'),limits=['Diagnostic recording is PRR-only; DNG/H264 paths are unchanged.','Reservation index is not hardware or strict arrival order.','own_end_mono_ns ends our handler, before vendor original callback.','No native pointer retained; metadata cannot distinguish sensor/ISP/driver cause.','Array overflow or uncommitted record marks partial coverage; absence of gap after coverage is not evidence.','Existing S recording/in_flight lifecycle contract inherited, not strengthened.'],installed=False,device_tested=False,camera_operations=False)
(H/'candidate-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps(dict(output=out,host=host,ABI=abi,recompiled=1,reused=len(r['reused_objects'])),indent=2))
