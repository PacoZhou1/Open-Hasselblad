from pathlib import Path
import json,subprocess,hashlib,difflib,re,ast
from elftools.elf.elffile import ELFFile
H=Path(__file__).resolve().parent;R=H.parents[2];E=R/'local-verification/30fps-slot-wait-20261117m';E.mkdir(parents=True,exist_ok=True)
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
I=R/'native-video/experimental/30fps-fix-20261117h/histogram/fused-prototype-i/resident-integration'
L=R/'native-video/experimental/30fps-init-fix-20261117l';lr=json.loads((L/'candidate-receipt.json').read_text());baseline=lr['outputs'][0];assert sha(baseline['path'])==baseline['sha256']=='bc5df942ffc0b3aeb637c46fdeffdef70776a3d16aad8977c89597aac0efe5c9'
ir=json.loads((R/'local-verification/30fps-fix-20261117i/histogram/fused-prototype-i/resident-integration/build-receipt.json').read_text());oldsrc=I/'30/resident.c';oldobj=I/'30/resident.o';cc=next(c.copy()for c in ir['commands']if '-c'in c and c[-1]==str(oldobj));ld=next(c.copy()for c in lr['commands']if '-shared'in c);inputs={p:sha(p)for p in ld if p.endswith('.o')};commands=[]
def run(c,allowed=(0,)):
 c=list(map(str,c));commands.append(c);p=subprocess.run(c,capture_output=True,text=True)
 if p.returncode not in allowed:raise RuntimeError(json.dumps(dict(command=c,rc=p.returncode,out=p.stdout,error=p.stderr)))
 return p
pre=R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder'
run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O1','-g','-fsanitize=address,undefined','-fno-omit-frame-pointer','-pthread','-I',pre,H/'test_slot_wait.c','-o',E/'host-slot-wait-tests'])
t=run([E/'host-slot-wait-tests']);(E/'host-tests.stdout.json').write_text(t.stdout);(E/'host-tests.stderr.txt').write_text(t.stderr);host=json.loads(t.stdout);assert host['cases']==3 and host['exitcode']==0
check=run(['git','diff','--no-index','--check',oldsrc,H/'resident.c'],allowed=(0,1));assert not check.stdout and not check.stderr
patch=''.join(difflib.unified_diff(oldsrc.read_text().splitlines(True),(H/'resident.c').read_text().splitlines(True),fromfile='a/resident.c',tofile='b/resident.c'))
patch+=''.join(difflib.unified_diff([], (H/'slot_wait.h').read_text().splitlines(True),fromfile='/dev/null',tofile='b/slot_wait.h'));(H/'slot-wait.patch').write_text(patch)
src=(H/'resident.c').read_text();start=src.index('char j[2048], st[192];');chunk=src[start:src.index('PRR_W, PRR_H, written',start)];fmt=''.join(ast.literal_eval(s)for s in re.findall(r'"(?:[^"\\]|\\.)*"',chunk));width={'llu':20,'u':10,'d':11,'f':48,'s':191};bound=len(re.sub(r'%(?:\.[0-9]+)?(llu|u|d|f|s)',lambda m:'9'*width[m[1]],fmt));assert bound+1<=2048
capacity=dict(buffer_bytes=2048,conservative_formatted_bytes_max=bound,including_terminator=bound+1,assumptions='uint32/uint64/int bounds; float fields <=FLT_MAX and printed double seconds derived from uint64 nanoseconds; st string <=191 bytes')
cc[cc.index('-c')+1]=str(H/'resident.c');cc[-1]=str(H/'resident.o');run(cc);newld=[cc[-1]if x==str(oldobj)else x for x in ld];newld[-1]=str(H/'libx2v_vot30_slotwait_20261117m.so');run(newld);assert all(sha(p)==s for p,s in inputs.items())
def inspect(p):
 with Path(p).open('rb')as f:
  e=ELFFile(f);req={};vr=e.get_section_by_name('.gnu.version_r')
  if vr:
   for v,aux in vr.iter_versions():
    for a in aux:req[a['vna_other']]=(a.name,v.name)
  vs=e.get_section_by_name('.gnu.version');symbols={}
  for i,s in enumerate(e.get_section_by_name('.dynsym').iter_symbols()):
   if not s.name:continue
   n=vs.get_symbol(i)['ndx']if vs else None;symbols[s.name]=dict(undefined=s['st_shndx']=='SHN_UNDEF',bind=s['st_info']['bind'],visibility=s['st_other']['visibility'],required_version=req.get(n&32767)if isinstance(n,int)else None)
  return symbols,[x.needed for x in e.get_section_by_name('.dynamic').iter_tags()if x.entry.d_tag=='DT_NEEDED']
a,an=inspect(baseline['path']);b,bn=inspect(newld[-1]);au={n:s for n,s in a.items()if s['undefined']};bu={n:s for n,s in b.items()if s['undefined']};assert au==bu and an==bn;assert {n for n,s in a.items()if not s['undefined']}=={n for n,s in b.items()if not s['undefined']};assert not any('__isoc' in n or '__errno_location'==n for n in b)
abi=dict(UND=len(bu),added=[],removed=[],import_names_bindings_versions_unchanged=True,DT_NEEDED_unchanged=True,exports_unchanged=True,baseline_L_receipt_sha256=sha(L/'candidate-receipt.json'),no_full_firmware_closure_repeated=True)
(E/'abi-delta.json').write_text(json.dumps(abi,indent=2)+'\n');out=dict(fps=30,path=newld[-1],sha256=sha(newld[-1]),bytes=Path(newld[-1]).stat().st_size)
r=dict(scope='30fps input-slot empty slowpath wait on existing enc.cv/mu, fixed 2ms REALTIME deadline; no pool/codec/warmup/ownership changes',outputs=[out],baseline=baseline,sources={str(H/n):sha(H/n)for n in ['resident.c','slot_wait.h','test_slot_wait.c','build.py']},patch=dict(path=str(H/'slot-wait.patch'),sha256=sha(H/'slot-wait.patch')),recompiled=[cc[-1]],reused_objects={p:s for p,s in inputs.items()if p!=str(oldobj)},commands=commands,build_exitcode=0,host_test=dict(**host,sanitizers='ASAN+UBSAN',source_sha256=sha(H/'test_slot_wait.c'),helper_sha256=sha(H/'slot_wait.h'),binary_sha256=sha(E/'host-slot-wait-tests'),host_only=True),metadata_capacity=capacity,abi=dict(path=str(E/'abi-delta.json'),sha256=sha(E/'abi-delta.json')),l_callback_reused=True,histogram_objects_reused=True,slot_wait_deadline_us=2000,counter_fields=['slot_wait_count','slot_wait_recovered','slot_wait_timeout','slot_wait_max_us'],limits=['REALTIME clock changes and scheduling can exceed 2ms wall time; not hard realtime.','timeout counts any slowpath which acquires no slot, including clock/timedwait errors.','Missing MONOTONIC timestamp samples do not update max_us.','Host timed release does not prove camera HAL callback latency or hardware throughput.'],installed=False,device_tested=False,camera_operations=False)
(H/'candidate-receipt.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(dict(output=out,host=host,capacity=capacity,ABI=abi,recompiled=1,reused=len(r['reused_objects'])),indent=2))
