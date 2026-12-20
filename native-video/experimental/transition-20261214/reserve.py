from build_reader import ROOT,HERE,SYS,SRC,sha,ELFFile
from pathlib import Path
import tempfile,json,os,subprocess
OUT=ROOT/'local-verification/remaining-20261214/transition/reserve'

def test():
    with tempfile.TemporaryDirectory() as t:
        d=Path(t); e=d/'slot'
        subprocess.run(['clang','-DX2V_HOST','-O2','-Wall','-Wextra','-Werror','-std=c11',
                        '-fsanitize=address,undefined',HERE/'reserve.c','-o',e],check=True)
        clips=d/'clips';meta=clips/'.x2v-meta';stage=clips/'.x2v-staging'
        def refused():
            r=subprocess.run([e],cwd=d,capture_output=True)
            assert r.returncode==1 and not r.stdout
        refused()
        meta.mkdir(parents=True)
        refused()
        stage.symlink_to(meta);refused();stage.unlink();stage.mkdir()
        code='X2V_PRR_20261215_020000'
        movie=clips/(code+'.mov');movie.write_text('old movie')
        side=meta/(code+'_1.json');side.write_text('old metadata')
        (stage/(code+'_2')).mkdir()
        jobs=[subprocess.Popen([e],cwd=d,stdout=subprocess.PIPE,text=True) for _ in range(16)]
        taken=set()
        for p in jobs:
            o=p.communicate(timeout=6)[0];assert p.returncode==0
            path=d/o.strip();assert path.parent==stage and path.is_dir()
            taken.add(path.name)
        assert taken=={code+'_'+str(i) for i in range(3,19)}
        assert movie.read_text()=='old movie' and side.read_text()=='old metadata'
        print("PASS: missing paths and link refused; 16 concurrent requests, no collisions")

def compile_slot():
    OUT.mkdir(parents=True,exist_ok=True)
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    import sys
    cli=[sys.executable,'-m','ziglang']
    objs=[]
    for src in [HERE/'reserve.c',SRC/'start.c']:
        obj=OUT/(src.stem+'.o')
        subprocess.run([*cli,'cc','-target','aarch64-linux-gnu','-std=c11','-Wall','-Wextra',
            '-DX2V_ANDROID','-Werror','-fPIE','-O2','-fno-stack-protector','-fvisibility=hidden','-c',src,'-o',obj],check=True)
        objs.append(obj)
    slot=OUT/'reserve'
    subprocess.run([*cli,'ld.lld','-m','aarch64linux','-pie','--entry=_start','--gc-sections',
          '--dynamic-linker=/system/bin/linker64','-z','now','-z','relro',
          *objs,SYS/'libc.so','-o',slot],check=True)
    with slot.open('rb') as f:
        table=ELFFile(f).get_section_by_name('.dynsym')
        imports=[i.name for i in table.iter_symbols() if i.name and i['st_shndx']=='SHN_UNDEF']
    assert not set(imports)&{'unlink','remove','rename','write','ioctl','system'}
    receipt={'source':sha(HERE/'reserve.c'),'sha256':sha(slot),'imports':imports}
    (OUT/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(receipt)
if __name__=='__main__':
    test()
    compile_slot()
