"""Rebuild D2 exactly before the trial. No writes into old releases or caches."""
import json
import os
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

from derive import EXP,OUT,LOCAL,ROOT,HERE,RELEASE,ROLL,core,sha
from attach import attach
from elftools.elf.elffile import ELFFile
from elftools.elf.hash import ELFHashTable

PIN='90b7775fa1c54109d0e4af73878b26c987c85aed2729627570e24861297612b1'
OLD=LOCAL/'remaining-20261214'
D2=ROOT/'releases/x2v-20261216d2-field/x2v-20261216d2-package.tar'
def js(path):
    return json.loads(path.read_bytes())


def recipe(rate,folder):
    base=OLD/'integrated'/str(rate)
    parent=base if rate==30 else OLD/'transition/sliced'/str(rate)
    rec=js(base/'receipt.json')
    assert all(sha(base/key)==value for key,value in rec['headers'].items())
    cc,ld=rec['commands']
    python=str(ROOT/'.venv/bin/python')
    assert cc[:4]==ld[:4]==[python,'-m','ziglang','cc']
    if rate!=30:
        old=next(i for i,v in enumerate(ld) if v.endswith('16-fps_guard_session.c.o'))
        ld[old]=str(OLD/'transition/protected'/str(rate)/'guard.o')
    ld[ld.index(cc[-1])]=str(folder/'resident.o')
    cc[-3]=str(folder/'resident.c')
    cc[-1]=str(folder/'resident.o')
    ld[-1]=str(folder/f'quality{rate}.so')
    before=cc.index('-I')
    includes=(EXP/'recording-incident-20261215/t',parent,base,EXP/'30fps-frame-evidence-20261117n',
              folder,HERE,ROLL,EXP/'dr-curve-20261214')
    cc[before:before]=[x for inc in includes for x in ('-I',str(inc))]
    for cmd in (cc,ld):cmd.insert(1,'-B')
    return cc,ld


def abi(path):
    with path.open('rb') as f:
        elf=ELFFile(f)
        assert elf.header.e_machine=='EM_AARCH64'
        dyn=elf.get_section_by_name('.dynamic')
        syms=elf.get_section_by_name('.dynsym')
        return (sorted(t.needed for t in dyn.iter_tags('DT_NEEDED')),
                sorted(s.name for s in syms.iter_symbols() if s['st_shndx']!='SHN_UNDEF'),
                {s.name for s in syms.iter_symbols() if s['st_shndx']=='SHN_UNDEF'})


def verify_reference(ref,result):
    # LLD stores the output filename and its hash. Separate those bytes from
    # the comparison, verify both fields against their true names. No edits.
    parts=[]
    for path in (ref,result):
        with path.open('rb') as f:
            elf=ELFFile(f)
            offset=elf.get_section_by_name('.gnu.version_d')['sh_offset']+8
            section=elf.get_section_by_name('.dynstr')
            name=str(path).encode()
            assert section.data().count(name)==1
            start=section['sh_offset']+section.data().index(name)
        data=path.read_bytes()
        assert int.from_bytes(data[offset:offset+4],'little')==ELFHashTable.elf_hash(name)
        parts.append((start,offset,len(name),data[:offset],data[offset+4:start],data[start+len(name):]))
    assert parts[0]==parts[1]
    assert (ref.parent/'resident.o').read_bytes()==(result.parent/'resident.o').read_bytes()


def build(rate,step,folder):
    assert rate in (24,25,30) and sha(D2)==PIN
    folder.mkdir(parents=True,exist_ok=True)
    if (folder/'build.json').exists():
        raise FileExistsError(folder/'build.json')
    stage=RELEASE/'receivers'/str(rate)
    ref=stage/f'quality{rate}.so'
    with tarfile.open(D2) as archive:
        assert ref.read_bytes()==archive.extractfile(f'payload/system/lib64/libx2v_quality{rate}_20261216d2.so').read()
    receipt=js(stage/'receipt.json')
    assert sha(stage/'resident.c')==receipt['source']
    assert sha(ref)==receipt['product']
    assert sha(stage/'raw_levels.inc')==receipt['publisher']
    for inc in list(stage.glob('*.h'))+[stage/'raw_levels.inc']:
        shutil.copyfile(inc,folder/inc.name)
    s=(stage/'resident.c').read_text()
    if step:
        control=OUT/f'r{rate}'/ref.name
        verify_reference(ref,control)
        core(folder)
        s=attach(s,rate,step)
    (folder/'resident.c').write_text(s)
    cc,ld=recipe(rate,folder)
    env=dict(os.environ,TMPDIR=str(folder),ZIG_LOCAL_CACHE_DIR=str(OUT/'cache-local'),
             ZIG_GLOBAL_CACHE_DIR=str(OUT/'cache-global'),CLANG_MODULE_CACHE_PATH=str(OUT/'clang'))
    for cmd in (cc,ld):subprocess.run(cmd,cwd=ROOT,env=env,check=True)
    result=folder/ref.name
    base,trial=abi(ref),abi(result)
    assert base[:2]==trial[:2]
    if not step:verify_reference(ref,result)
    report=dict(fps=rate,step=step,source=sha(folder/'resident.c'),library=sha(result),reference=sha(ref),
                added=sorted(trial[2]-base[2]),removed=sorted(base[2]-trial[2]),D2=PIN,
                scope='cross compile only; no install',files={p.name:sha(p) for p in folder.iterdir() if p.is_file()})
    if step:
        report['monitor_inputs']={p.name:sha(p) for p in sorted(HERE.glob('*.inc'))}
        report['rolloff']=sha(ROLL/'x2v_rolloff.h')
    (folder/'build.json').write_text(json.dumps(report,indent=2)+'\n')
    print(rate,step,report['library'],report['added'],flush=True)
if __name__=='__main__':
    step=int(sys.argv[1])
    name={0:'reference',12:'shared',2:'fast'}[step]
    for r in map(int,sys.argv[2:]):
        path=OUT/'v3'/name/str(r) if step else OUT/f'r{r}'
        if not step and (path/'build.json').exists():
            verify_reference(RELEASE/'receivers'/str(r)/f'quality{r}.so',path/f'quality{r}.so')
            continue
        build(r,step,path)
