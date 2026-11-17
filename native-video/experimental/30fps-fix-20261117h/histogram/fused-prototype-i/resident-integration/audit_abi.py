from pathlib import Path
import json,hashlib
from elftools.elf.elffile import ELFFile
H=Path(__file__).resolve().parent;P=H.parent;R=P.parents[4];E=R/'local-verification/30fps-fix-20261117i/histogram/fused-prototype-i/resident-integration';S=R/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system';sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
def inspect(p):
 with p.open('rb')as f:
  e=ELFFile(f);assert e['e_machine']=='EM_AARCH64';section=e.get_section_by_name('.dynsym');vs=e.get_section_by_name('.gnu.version');req={};defined={}
  vn=e.get_section_by_name('.gnu.version_r')
  if vn:
   for ver,aux in vn.iter_versions():
    for x in aux:req[x['vna_other']]={'name':x.name,'requested_provider':ver.name}
  vd=e.get_section_by_name('.gnu.version_d')
  if vd:
   for ver,aux in vd.iter_versions():defined[ver['vd_ndx']]=next(aux).name
  syms=[]
  for i,s in enumerate(section.iter_symbols()):
   if not s.name:continue
   idx=vs.get_symbol(i)['ndx']if vs else'VER_NDX_GLOBAL';version=None;hidden=False
   if isinstance(idx,int):hidden=bool(idx&0x8000);version=(req.get(idx&0x7fff)if s['st_shndx']=='SHN_UNDEF'else defined.get(idx&0x7fff))
   syms.append(dict(name=s.name,bind=s['st_info']['bind'],undefined=s['st_shndx']=='SHN_UNDEF',visibility=s['st_other']['visibility'],version=version,hidden_version=hidden))
  dyn=e.get_section_by_name('.dynamic');needed=[x.needed for x in dyn.iter_tags()if x.entry.d_tag=='DT_NEEDED']if dyn else[]
  return dict(path=str(p),sha256=sha(p),needed=needed,symbols=syms)
def exports(d):return [s for s in d['symbols']if not s['undefined']and s['bind']in ['STB_GLOBAL','STB_WEAK']and s['visibility']in ['STV_DEFAULT','STV_PROTECTED']]
providers=[R/'releases/x2v-20261117b-gyro-export/files/system/lib64/libx2v_motion_capture_20261117b.so',R/'releases/x2v-20261116c/files/system/lib64/libx2v_mfguard_meta_20261116c.so'];preload={}
for p in providers:
 d=inspect(p)
 for s in exports(d):preload.setdefault(s['name'],[]).append(dict(path=str(p),sha256=d['sha256'],version=s['version']))
rows=[];alldeps={}
for fps in [24,25,30]:
 p=H/str(fps)/f'libx2v_vot{fps}_fusedhist_candidate_20261117i.so';d=inspect(p);g=inspect(R/f'native-video/experimental/full-review-fixes-20261117/capture/{fps}/libx2v_vot{fps}_writerfix_20261117.so');h=inspect(R/f'native-video/experimental/30fps-fix-20261117h/histogram/fused-prototype/resident-integration/{fps}/libx2v_vot{fps}_fusedhist_candidate_20261117h.so');gu={x['name']:x for x in g['symbols']if x['undefined']};hu={x['name']:x for x in h['symbols']if x['undefined']};du={x['name']:x for x in d['symbols']if x['undefined']};assert not any('__isoc' in x['name']for x in d['symbols'])
  # Resolve exactly the actual DT_NEEDED transitive firmware providers.
 queue=d['needed'][:];seen=set();provided={}
 while queue:
  name=queue.pop()
  if name in seen:continue
  seen.add(name);q=S/'lib64'/name;assert q.is_file(),('missing DT provider',name)
  dep=alldeps.setdefault(str(q),inspect(q));queue.extend(dep['needed'])
  for s in exports(dep):provided.setdefault(s['name'],[]).append(dict(path=str(q),sha256=dep['sha256'],version=s['version'],hidden_version=s['hidden_version']))
 audit=[];unresolved=[];version_errors=[]
 for name,s in du.items():
  direct=provided.get(name,[]);interpose=preload.get(name,[])
  if direct:kind='firmware_DT_NEEDED_closure'
  elif interpose and name in gu:kind='inherited_preload_interpose_weak'if s['bind']=='STB_WEAK'else'inherited_preload_interpose_strong'
  elif s['bind']=='STB_WEAK'and name in gu:kind='inherited_optional_weak'
  else:kind='UNRESOLVED';unresolved.append(name)
  required=s['version']['name']if isinstance(s['version'],dict)else None
  if required and not any(x['version']==required for x in direct+interpose):version_errors.append(dict(name=name,required=required,providers=direct+interpose))
  audit.append(dict(**s,classification=kind,inherited_17g=name in gu,inherited_17h=name in hu,DT_providers=direct,preload_providers=interpose))
 assert not unresolved,unresolved
 assert not version_errors,version_errors
 assert set(du)-set(hu)=={'strtol'},set(du)-set(hu)
 assert set(hu)-set(du)=={'__isoc99_fscanf'},set(hu)-set(du)
 rows.append(dict(fps=fps,path=str(p),sha256=d['sha256'],DT_NEEDED=d['needed'],transitive_provider_count=len(seen),undefined_count=len(du),added_vs_17h=sorted(set(du)-set(hu)),removed_vs_17h=sorted(set(hu)-set(du)),added_vs_17g=sorted(set(du)-set(gu)),imports=audit,unresolved_strong=[],version_errors=[],isoc_imports=[]))
result=dict(scope='all final resident DSO UND imports, actual firmware DT_NEEDED closure exports/versions, explicit inherited preload providers; no device operation',rates=rows,firmware_providers={p:dict(sha256=d['sha256'],DT_NEEDED=d['needed'])for p,d in alldeps.items()},inherited_preload_providers={str(p):sha(p)for p in providers},all_new_imports_resolved=True,all_final_imports_accounted_for=True,no_isoc_symbols=True,glibc_alias_used=False)
(E/'abi-audit.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps([dict(fps=x['fps'],UND=x['undefined_count'],providers=x['transitive_provider_count'],added=x['added_vs_17h'],removed=x['removed_vs_17h'],inherited_interpose=[y['name']for y in x['imports']if 'interpose'in y['classification']],version_errors=x['version_errors'])for x in rows],indent=2))
