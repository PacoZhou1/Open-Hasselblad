from pathlib import Path
import json, subprocess, hashlib, difflib
from elftools.elf.elffile import ELFFile
H=Path(__file__).resolve().parent; R=H.parents[2]
E=R/'local-verification/30fps-dynamic-rows-20261117q'; E.mkdir(parents=True,exist_ok=True)
M=R/'native-video/experimental/30fps-callback-priority-20261117p'
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
mr=json.loads((M/'candidate-receipt.json').read_text()); baseline=mr['outputs'][0]
assert sha(baseline['path'])==baseline['sha256']=='ded36000f1b8298785af0073791703c148ac1a3574a301128197ed0a6f7f0f4b'
cc=next(c.copy() for c in mr['commands'] if '-c' in c and c[-1]==str(M/'resident.o'))
ld=next(c.copy() for c in mr['commands'] if '-shared' in c)
inputs={p:sha(p) for p in ld if p.endswith('.o')}; commands=[]
def run(c,allowed=(0,)):
 c=list(map(str,c)); commands.append(c); p=subprocess.run(c,capture_output=True,text=True)
 if p.returncode not in allowed: raise RuntimeError(json.dumps(dict(command=c,rc=p.returncode,out=p.stdout,error=p.stderr)))
 return p
F=R/'native-video/experimental/30fps-fix-20261117h/histogram/fused-prototype-i'
B=R/'local-verification/30fps-fix-20261117h/histogram/fused-prototype/scalar'
PRE=R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder'
host_objects=[B/n for n in ['baseline30.o','observed_all.c.o','observed_class.c.o','fused_pre.c.o','reduce.c.o']]
real=R/'native-video/outputs/source-isolated-061645/raw-3920x2946-stride7936.bin';assert real.stat().st_size==23379456
run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread','-I',F,'-I',PRE,H/'test_dynamic_rows.c',*host_objects,'-lm','-o',E/'host-dynamic-rows-tests'])
t=run([E/'host-dynamic-rows-tests',real]);(E/'host-tests.stdout.json').write_text(t.stdout);(E/'host-tests.stderr.txt').write_text(t.stderr)
host=json.loads(t.stdout);assert host['cases']==2 and host['exitcode']==0
check=run(['git','diff','--no-index','--check',M/'resident.c',H/'resident.c'],allowed=(0,1)); assert not check.stdout and not check.stderr
patch=''.join(difflib.unified_diff((M/'resident.c').read_text().splitlines(True),(H/'resident.c').read_text().splitlines(True),fromfile='a/resident.c',tofile='b/resident.c'))
patch+=''.join(difflib.unified_diff((M/'priority_scope.h').read_text().splitlines(True),(H/'priority_scope.h').read_text().splitlines(True),fromfile='a/priority_scope.h',tofile='b/priority_scope.h'))
patch+=''.join(difflib.unified_diff([], (H/'dynamic_rows.h').read_text().splitlines(True),fromfile='/dev/null',tofile='b/dynamic_rows.h'));(H/'dynamic-rows.patch').write_text(patch)
cc[cc.index('-c')+1]=str(H/'resident.c'); cc[-1]=str(H/'resident.o'); cc[cc.index('-c'):cc.index('-c')]=['-I',str(M)]; run(cc)
newld=[str(H/'resident.o') if x==str(M/'resident.o') else x for x in ld]; newld[-1]=str(H/'libx2v_vot30_dynamicrows_20261117q.so'); run(newld)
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
r=dict(scope='p baseline with atomic 32-row dynamic dispatch; same four executors, full pool join, unchanged image/hist/black/encoder objects',outputs=[out],baseline=baseline,sources={str(H/n):sha(H/n) for n in ['resident.c','priority_scope.h','dynamic_rows.h','test_dynamic_rows.c','build.py']},patch=dict(path=str(H/'dynamic-rows.patch'),sha256=sha(H/'dynamic-rows.patch')),recompiled=[cc[-1]],reused_objects={p:s for p,s in inputs.items() if p!=str(M/'resident.o')},commands=commands,build_exitcode=0,host_test=dict(**host,sanitizers='ASAN+UBSAN',source_sha256=sha(H/'test_dynamic_rows.c'),helper_sha256=sha(H/'dynamic_rows.h'),binary_sha256=sha(E/'host-dynamic-rows-tests'),host_only=True,real_input=dict(path=str(real),sha256=sha(real),bytes=real.stat().st_size),host_reused_scalar_objects={str(p):sha(p) for p in host_objects},sanitizer_scope='new row helper and host harness instrumented; unchanged scalar algorithm objects reused; prior algorithm ASAN/UBSAN evidence inherited'),abi=dict(path=str(E/'abi-delta.json'),sha256=sha(E/'abi-delta.json')),l_callback_reused=True,histogram_objects_reused=True,m_slot_wait_source_reused=True,trace=dict(path='/tmp/x2v-live/priority-evidence.jsonl',capacity=1024,record_bytes=120,export='after recording=0+in_flight drain; temp/close/rename',n_trace_unchanged=True,row_chunk=32,expected_rows=2912,expected_chunks=91,priority_schema=2),limits=['Restore failure or external priority conflict invalidates experimental PASS; never overwrite an externally changed priority.','Part wall timing now covers each executor full dynamic loop, not a fixed quarter; includes scheduling/preemption, not CPU time.','X2V_PRR_PRIORITY_BOOST=0 is constructor-only off control with identical part probes; default on.','No SCHED_FIFO/RR, native query, allocation or file IO is added inside callback.','All priority syscalls preserve caller errno; logical processing/returns are unchanged.'],installed=False,device_tested=False,camera_operations=False)
(H/'candidate-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
print(json.dumps(dict(output=out,host=host,ABI=abi,recompiled=1,reused=len(r['reused_objects'])),indent=2))
