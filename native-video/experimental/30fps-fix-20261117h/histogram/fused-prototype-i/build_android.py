from pathlib import Path
import sys,subprocess,json,hashlib
from elftools.elf.elffile import ELFFile
from capstone import Cs,CS_ARCH_ARM64,CS_MODE_ARM
H=Path(__file__).resolve().parent;R=H.parents[4];E=R/'local-verification/30fps-fix-20261117i/histogram/fused-prototype-i';B=H/'android-build';B.mkdir(exist_ok=True);S=R/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system';pre=R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder'
commands=[]
def run(c):
 c=list(map(str,c));commands.append(c);p=subprocess.run(c,capture_output=True,text=True);assert p.returncode==0,p.stderr
objects=[]
for name in ['fused_pre.c','observed_all.c','observed_class.c','reduce.c','engine.c']:
 obj=B/(name+'.o');run([sys.executable,'-m','ziglang','cc','-target','aarch64-linux-gnu','-O2','-std=c11','-Wall','-Wextra','-Werror','-D_GNU_SOURCE','-DX2V_ANDROID','-fPIC','-fno-stack-protector','-fno-builtin-memcmp','-mno-outline-atomics','-I',H,'-I',pre,'-c',H/name,'-o',obj]);objects.append(obj)
exports=B/'exports.map';exports.write_text('{ global: x2v_hist_*; x2v_fused_*; local: *; };\n');binary=B/'libx2v_fused_hist_prototype_20261117h.so';run([sys.executable,'-m','ziglang','ld.lld','-m','aarch64linux','-shared','-z','now','-z','relro',f'--version-script={exports}',*objects,S/'lib64/libc.so','-o',binary])
with(S/'lib64/libc.so').open('rb')as f:
 libc=ELFFile(f);provided={s.name for s in libc.get_section_by_name('.dynsym').iter_symbols()if s['st_shndx']!='SHN_UNDEF'}
 # Opaque pthread_attr storage: Bionic initializes through32+8, stack size16.
 attr={}
 for name in ['pthread_attr_init','pthread_attr_setstacksize','pthread_attr_destroy']:
  s=next(s for s in libc.get_section_by_name('.dynsym').iter_symbols()if s.name==name);sec=libc.get_section(s['st_shndx']);data=sec.data()[s['st_value']-sec['sh_addr']:s['st_value']-sec['sh_addr']+s['st_size']];attr[name]=[f'{i.address:x} {i.mnemonic} {i.op_str}'for i in Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(data,s['st_value'])]
with binary.open('rb')as f:
 elf=ELFFile(f);ds=elf.get_section_by_name('.dynsym');imports=[s.name for s in ds.iter_symbols()if s.name and s['st_shndx']=='SHN_UNDEF'];exports=[s.name for s in ds.iter_symbols()if s.name and s['st_shndx']!='SHN_UNDEF'];needed=[t.needed for t in elf.get_section_by_name('.dynamic').iter_tags()if t.entry.d_tag=='DT_NEEDED'];assert needed==['libc.so'];assert all(x in provided for x in imports),imports
 allowed={'memset','memcmp','nanosleep','pthread_create','pthread_join','pthread_attr_init','pthread_attr_setstacksize','pthread_attr_destroy'};assert set(imports)<=allowed,imports
 assert not any(elf.get_section_by_name(n)for n in ['.init_array','.preinit_array','.fini_array'])
 assert not any(p['p_type']=='PT_LOAD'and p['p_flags']&3==3 for p in elf.iter_segments())
 assert all(x.startswith(('x2v_hist_','x2v_fused_'))for x in exports)
 # Keep whole disassembly as offline review evidence, not per-frame logging.
 asm={}
 for name in ['x2v_observed_all_rows','x2v_observed_class_rows']:
  st=elf.get_section_by_name('.symtab');s=next(x for x in st.iter_symbols()if x.name==name);sec=elf.get_section(s['st_shndx']);data=sec.data()[s['st_value']-sec['sh_addr']:s['st_value']-sec['sh_addr']+s['st_size']];asm[name]=[f'{i.address:x} {i.mnemonic} {i.op_str}'for i in Cs(CS_ARCH_ARM64,CS_MODE_ARM).disasm(data,s['st_value'])]
(E/'android-observers-disassembly.json').write_text(json.dumps(asm,indent=2)+'\n')
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest();receipt=dict(artifact=str(binary),sha256=sha(binary),bytes=binary.stat().st_size,needed=needed,imports=imports,exports=exports,commands=commands,sources={n:sha(H/n)for n in ['fused_hist.h','stats_layout.h','fused_pre.c','observed_all.c','observed_class.c','reduce.c','engine.c','build_android.py']},libc_sha256=sha(S/'lib64/libc.so'),opaque_attr_proof=attr,worker_stack_bytes=256<<10,installed=False,device_executed=False,constructors=False,camera_operations=False)
(E/'android-build-receipt.json').write_text(json.dumps(receipt,indent=2)+'\n');print(json.dumps({k:v for k,v in receipt.items()if k not in ['commands','opaque_attr_proof']},indent=2))
