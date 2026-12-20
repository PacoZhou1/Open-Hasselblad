"""Cross-build into a private directory only; never launches an ARM binary."""
import hashlib
import json
import os
import subprocess
import tempfile
import sys
from elftools.elf.elffile import ELFFile
from probe import BASE,ENC,EXP,HERE,L,OUT,ROOT,encoder,receiver


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def info(p):
    with p.open('rb') as stream:
        elf=ELFFile(stream)
        assert elf.header.e_machine=='EM_AARCH64'
        syms=elf.get_section_by_name('.dynsym')
        exports=sorted((s.name,s.entry.st_shndx=='SHN_UNDEF') for s in syms.iter_symbols())
        deps=sorted(t.needed for t in elf.get_section_by_name('.dynamic').iter_tags('DT_NEEDED'))
        return (exports,deps),dict(file=p.stat().st_size,bss=elf.get_section_by_name('.bss').data_size,
                                    loads=sum(s.header.p_memsz for s in elf.iter_segments('PT_LOAD')))


def build(prefix=False):
    pin=json.loads((BASE/'receipt.json').read_text())
    assert sha(BASE/'resident.c')==pin['source'] and sha(BASE/'g50.so')==pin['binary']
    cmds=json.loads((L/'remaining-20261214/g50triplet/receipt.json').read_text())['commands']
    enc,cc,link=cmds[2],cmds[-2],cmds[-1]
    assert all(x[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc'] for x in (enc,cc,link))
    at=cc.index('-I')
    extra=[HERE,BASE,ENC,L/'remaining-20261214/g50colour',EXP/'next-20261215',
           EXP/'recording-incident-20261215/t',EXP/'highiso-strong-20261214']
    cc[at:at]=[val for folder in extra for val in ('-I',str(folder))]
    out=OUT/'prefix' if prefix else OUT
    dest=out/'g50.so'
    out.mkdir(parents=True,exist_ok=True)
    transform=receiver
    if prefix:
        from prefix import change
        transform=lambda x:change(receiver(x))
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        tmp=OUT/td
        env=dict(os.environ,ZIG_LOCAL_CACHE_DIR=str(tmp/'local'),ZIG_GLOBAL_CACHE_DIR=str(tmp/'global'),
                 TMPDIR=td,PYTHONDONTWRITEBYTECODE='1')
        for cmd,path,fn in [(enc,ENC/'prr_enc.c',encoder),(cc,BASE/'resident.c',transform)]:
            src=tmp/path.name
            src.write_text(fn(path.read_text()))
            obj=src.with_suffix('.o')
            link[link.index(cmd[-1])]=str(obj)
            cmd[-3]=str(src)
            cmd[-1]=str(obj)
            subprocess.run(cmd,check=True,cwd=ROOT,env=env)
        link[-1]=str(tmp/'test.so')
        subprocess.run(link,check=True,cwd=ROOT,env=env)
        before,sz=info(BASE/'g50.so')
        after,new=info(tmp/'test.so')
        assert before==after,(set(before[0])^set(after[0]),before[1],after[1])
        assert new['bss']-sz['bss']<217*1024
        (tmp/'test.so').replace(dest)
    doc=dict(pin,baseline=pin['binary'],binary=sha(dest),
             source=hashlib.sha256(transform((BASE/'resident.c').read_text()).encode()).hexdigest(),
             encoder=hashlib.sha256(encoder((ENC/'prr_enc.c').read_text()).encode()).hexdigest(),
             queue=sha(HERE/'pressure_marks.h'),original=sz,measured=new,unchanged_abi=True,
             delta={k:new[k]-sz[k] for k in sz},camera_tested=False)
    doc['first_4k_buffered']=prefix
    assert sha(BASE/'view.conf')==pin['config']
    (out/'view.conf').write_bytes((BASE/'view.conf').read_bytes())
    (out/'receipt.json').write_text(json.dumps(doc,indent=2)+'\n')
    print(doc['delta'],doc['binary'])


if __name__=='__main__':
    build('--prefix' in sys.argv)
