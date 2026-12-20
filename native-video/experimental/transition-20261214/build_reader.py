"""Build a private, read-only probe against the camera's system libraries."""
from pathlib import Path
import subprocess,sys,json,os,hashlib
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/remaining-20261214/transition/reader'
SYS=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
SRC=HERE.parent/'prores-raw-encoder'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def build():
    OUT.mkdir(parents=True,exist_ok=True)
    assert not (OUT/'staged').exists()
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    cli=[sys.executable,'-m','ziglang']
    objects=[]
    for src in (HERE/'state.c',SRC/'start.c'):
        obj=OUT/(src.stem+'.o')
        subprocess.run([*cli,'cc','-target','aarch64-linux-gnu','-std=c11','-O2','-Wall','-Wextra',
            '-Werror','-fPIE','-fno-stack-protector','-fvisibility=hidden','-c',src,'-o',obj],check=True)
        objects.append(obj)
    lib=[SYS/'libc.so',SYS/'libdbus.so']
    dest=OUT/'x2v_state'
    subprocess.run([*cli,'ld.lld','-m','aarch64linux','-pie','--entry=_start','--gc-sections',
         '--dynamic-linker=/system/bin/linker64','-z','now','-z','relro','--allow-shlib-undefined',
         *objects,*lib,'-o',dest],check=True)
    with dest.open('rb') as stream:
        e=ELFFile(stream)
        refs=[s.name for s in e.get_section_by_name('.dynsym').iter_symbols() if s.name and s['st_shndx']=='SHN_UNDEF']
        assert not any(n.startswith(('dbus_message_new_signal','dbus_bus_request','system','exec','open','ioctl')) for n in refs)
    r=dict(sha256=sha(dest),bytes=dest.stat().st_size,imports=refs,source=sha(HERE/'state.c'))
    (OUT/'receipt.json').write_text(json.dumps(r,indent=2)+'\n')
    print(r['sha256'][:16],r['bytes'],len(refs))
if __name__=='__main__':build()
