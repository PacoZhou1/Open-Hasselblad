from pathlib import Path
import json,subprocess,hashlib,difflib
from elftools.elf.elffile import ELFFile
H=Path(__file__).resolve().parent;R=H.parents[2];E=R/'local-verification/30fps-init-fix-20261117l';E.mkdir(parents=True,exist_ok=True)
sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
I=R/'native-video/experimental/30fps-fix-20261117h/histogram/fused-prototype-i/resident-integration';ic=json.loads((I/'candidate-receipt.json').read_text());baseline=next(x for x in ic['outputs']if x['fps']==30);assert sha(baseline['path'])==baseline['sha256']
ib=Path(ic['build_receipt']['path']);assert sha(ib)==ic['build_receipt']['sha256'];recipe=json.loads(ib.read_text());ld=next(c.copy()for c in recipe['commands']if '-shared'in c and c[-1]==baseline['path'])
B=R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30';br=json.loads((B/'receipt.json').read_text());oldobj=str(B/'16-fps_guard_session.c.o');cc=next(c.copy()for c in br['commands']if '-c'in c and c[-1]==oldobj);oldsrc=Path(cc[cc.index('-c')+1]);relative=str(oldsrc).split('/input-snapshot/',1)[1];assert sha(oldsrc)==br['sources'][relative]
inputs={p:sha(p)for p in ld if p.endswith('.o')};commands=[]
def run(c,allowed=(0,)):
 c=list(map(str,c));commands.append(c);p=subprocess.run(c,capture_output=True,text=True)
 if p.returncode not in allowed:raise RuntimeError(json.dumps(dict(command=c,rc=p.returncode,out=p.stdout,error=p.stderr)))
 return p
check=run(['git','diff','--no-index','--check',oldsrc,H/'fps_guard_session.c'],allowed=(0,1));assert not check.stdout and not check.stderr
(H/'owned-stream-info.patch').write_text(''.join(difflib.unified_diff(oldsrc.read_text().splitlines(True),(H/'fps_guard_session.c').read_text().splitlines(True),fromfile='a/fps_guard_session.c',tofile='b/fps_guard_session.c')))
cc[cc.index('-c')+1]=str(H/'fps_guard_session.c');cc[-1]=str(H/'fps_guard_session.o');run(cc)
newld=[cc[-1]if x==oldobj else x for x in ld];newld[-1]=str(H/'libx2v_vot30_streaminfo_init_20261117l.so');run(newld)
assert all(sha(p)==s for p,s in inputs.items())
def abi(p):
 with Path(p).open('rb')as f:
  e=ELFFile(f);req={};vr=e.get_section_by_name('.gnu.version_r')
  if vr:
   for v,aux in vr.iter_versions():
    for a in aux:req[a['vna_other']]=(a.name,v.name)
  vs=e.get_section_by_name('.gnu.version');symbols={}
  for i,s in enumerate(e.get_section_by_name('.dynsym').iter_symbols()):
   if not s.name:continue
   idx=vs.get_symbol(i)['ndx']if vs else None
   symbols[s.name]=dict(undefined=s['st_shndx']=='SHN_UNDEF',bind=s['st_info']['bind'],visibility=s['st_other']['visibility'],required_version=req.get(idx&32767)if isinstance(idx,int)else None)
  needed=[x.needed for x in e.get_section_by_name('.dynamic').iter_tags()if x.entry.d_tag=='DT_NEEDED']
  return symbols,needed
old,on=abi(baseline['path']);new,nn=abi(newld[-1]);ou={n:s for n,s in old.items()if s['undefined']};nu={n:s for n,s in new.items()if s['undefined']};assert ou==nu and on==nn;assert {n for n,s in old.items()if not s['undefined']}=={n for n,s in new.items()if not s['undefined']};assert not any('__isoc' in n for n in new)
a=dict(added=[],removed=[],undefined_unchanged=True,UND=len(nu),DT_NEEDED_unchanged=True,exports_unchanged=True,baseline_ABI=ic['abi_audit'],scope='same final import names/bindings/versions and needed libraries as frozen 17i30; no new import provider assumption')
(E/'abi-delta.json').write_text(json.dumps(a,indent=2)+'\n')
host=json.loads((E/'host-tests.stdout.json').read_text());assert host['exitcode']==0
out=dict(fps=30,path=newld[-1],sha256=sha(newld[-1]),bytes=Path(newld[-1]).stat().st_size)
r=dict(scope='source-only owned callback interception at ops+0x180; narrowly admitted unselected query-current property5 from PDAF init caller; no native instruction patch/trampoline/shadow context',outputs=[out],sources={str(H/n):sha(H/n)for n in ['fps_guard_session.c','stream_info_pins.h','pin-source.json','generate_pins.py','test_stream_info.c','build.py']},patch=dict(path=str(H/'owned-stream-info.patch'),sha256=sha(H/'owned-stream-info.patch')),baseline=baseline,recompiled=[cc[-1]],reused_objects={p:s for p,s in inputs.items()if p!=oldobj},commands=commands,build_exitcode=0,host_test=dict(**host,sanitizers='ASAN+UBSAN',test_binary_sha256=sha(E/'host-stream-info-tests'),source_sha256=sha(H/'test_stream_info.c'),production_source_sha256=sha(H/'fps_guard_session.c'),pins_sha256=sha(H/'stream_info_pins.h'),host_only=True),abi=dict(path=str(E/'abi-delta.json'),sha256=sha(E/'abi-delta.json')),histogram='frozen 17i30 resident and 5 fusion objects unchanged; ON setting unchanged',logical_count=28,physical_rows=28,FF_address_read=False,context_writes=False,hardware_calls_in_fallback=False,diagnostic_lines_max=4,pin_bytes=0x318+0x90+0x10+0x18,RA_required='librcam bias+0x2ce300',limits=['Native Init/Deinit serialization inherited, not independently proven.','Host tests do not execute vendor code, sensor hardware, real caller LR or a cold boot.','FF pre_filter and other non-init callers fail -3 without output writes.','Successful exception does not prove AF or recording pipeline readiness.'],installed=False,device_tested=False,camera_operations=False)
(H/'candidate-receipt.json').write_text(json.dumps(r,indent=2)+'\n');print(json.dumps(dict(output=out,own_TU_recompiled=1,reused_objects=len(r['reused_objects']),host=host,ABI=a),indent=2))
