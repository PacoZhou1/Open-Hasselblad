"""Project-source fix: use the same validated PDAF initialization guard at all three rates."""
from pathlib import Path
import subprocess,shutil,sys,os,hashlib,json
from patch import HERE,one
sys.path.insert(0,str(HERE.parent/'highiso-strong-20261214'))
from make import elf_abi,sha
ROOT=HERE.parents[2]
B=ROOT/'local-verification/remaining-20261214'
F=HERE.parent/'30fps-init-fix-20261117l'
G=HERE.parent/'x2v-touch-tracking-20261110/build-g'
TRIAL=B/'transition/protected'
def read(p):return json.loads(p.read_text())
def recipe(fps):
    return next(cmd.copy() for cmd in read(G/str(fps)/'receipt.json')['commands']
                if cmd[-1].endswith('16-fps_guard_session.c.o'))
def at_rate(code,fps):
    assert fps in (24,25)
    s=one(code,'hb=24 driver=18 requested=', 'hb=24 driver=17 requested=')
    s=one(s,'applied=30/1',f'applied={fps}/1')
    assert s.count('ratio[2]={30,1}')==2
    return s.replace('ratio[2]={30,1}', 'ratio[2]={'+str(fps)+',1}')
def build(fps):
    m=read(B/'20261214j/manifest.json')
    f=read(F/'candidate-receipt.json')
    assert f['host_test']['production_source_sha256']==sha(F/'fps_guard_session.c')
    assert f['host_test']['pins_sha256']==sha(F/'stream_info_pins.h')
    d=TRIAL/str(fps)
    assert not (TRIAL/'staged').exists()
    d.mkdir(parents=True,exist_ok=True)
    c=recipe(fps)
    c30=recipe(30)
    assert Path(c[-3]).read_text()==at_rate(Path(c30[-3]).read_text(),fps)
    include=lambda args:[Path(args[i+1]) for i,a in enumerate(args) if a=='-I']
    for name in ['fps_guard.h','fps_guard_pins.h']:
        digest=lambda a:sha(next(p/name for p in include(a) if (p/name).is_file()))
        assert digest(c)==digest(c30)
    for name in ('stream_info_pins.h','test_stream_info.c'):shutil.copyfile(F/name,d/name)
    (d/'fps_guard_session.c').write_text(at_rate((F/'fps_guard_session.c').read_text(),fps))
    flags=[arg for p in include(c) if (p/'fps_guard.h').exists() or (p/'fps_guard_pins.h').exists() for arg in ('-I',p)]
    subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O1','-g',
                    '-fsanitize=address,undefined','-fno-omit-frame-pointer',*flags,
                    d/'test_stream_info.c','-o',d/'guard-test'],check=True)
    check=subprocess.run([d/'guard-test'],check=True,capture_output=True,text=True)
    c[-3]=str(d/'fps_guard_session.c')
    original=Path(c[-1]);c[-1]=str(d/'guard.o')
    subprocess.run(c,cwd=ROOT,check=True)
    old=B/'integrated'/str(fps)
    obj=f'quality{fps}.so'
    cmd=read(old/'receipt.json')['commands'][1]
    assert sha(old/obj)==m['files'][f'/system/lib64/libx2v_quality{fps}_20261214j.so']
    idx=next(i for i,n in enumerate(cmd) if n.endswith('16-fps_guard_session.c.o'))
    assert sha(Path(cmd[idx]))==sha(original)
    cmd[idx]=c[-1];cmd[-1]=str(d/obj)
    subprocess.run(cmd,cwd=ROOT,check=True)
    assert elf_abi(old/obj)==elf_abi(d/obj)
    result=dict(fps=fps,driver=17,parent=sha(old/obj),source=sha(d/'fps_guard_session.c'),
                reviewed_30_source=sha(F/'fps_guard_session.c'),host=check.stdout.strip(),sha256=sha(d/obj))
    (d/'receipt.json').write_text(json.dumps(result,indent=2)+'\n')
    print(fps,result['sha256'][:14],result['host'][:125])
if __name__=='__main__':
    for fps in [25,24]:build(fps)
