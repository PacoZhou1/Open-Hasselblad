"""Temporary arm64 24p metrology candidate, never included in the boot package."""
from pathlib import Path
import json,hashlib,sys,subprocess as sp
HERE=Path(__file__).resolve().parent
EX=HERE.parent
ROOT=HERE.parents[2]
L=ROOT/'local-verification'
Q=L/'quality-20261214'
DR=EX/'dr-curve-20261214'
RECORD=L/'dr-curve-20261214/record-probe'
SAMPLE=EX/'rx25_async_writer/candidate'
SYS=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system'
PIN='8486fa7ce0b400992358ad92c445ad026a3784703accf2bae8a490ed10b2ff52'
sys.path.insert(0,str(EX/'standby-usb-noise-20261209/dpc'))
from build_multirate_oem_candidate import elf_abi,one,sha
def source(text):
    tag='static void on_raw(void *frame)\n'
    text=one(text,tag,'#define DR_FPS 24\n#define DR_MODE 17\n#include "dr_record.inc"\n'+tag)
    text=one(text,'    arm_oem_dpc_clip();\n','    arm_oem_dpc_clip();\n    dr_on_start();\n')
    tag='        nr_clock(u32(frame,0xb4),u64(frame,0x30));'
    text=one(text,tag,'''        dr_record_frame(&dr_clip,frame,src,X2V_BYTES,X2V_WIDTH,X2V_HEIGHT,X2V_STRIDE,
             atomic_load(&S.clip),u32(frame,0xb4),u64(frame,0x30),black,pre.white);
'''+tag)
    key='static void end_clip(unsigned seq)\n'
    head,body=text.split(key)
    tag='    finish_clip(j, n, written, atomic_load(&S.dropped), secs, e);'
    text=head+key+one(body,tag,'    dr_on_end(written,e);\n'+tag)
    assert text.index('duss_hal_mem_sync_ext(handle, 1, 0, X2V_BYTES)')<text.index('g50_black(&pre,src,')<text.index('dr_record_frame(')<text.index('        preprocess(src,')<text.index('        oem_dpc_encode(')<text.index('if (mapped) { int e = duss_hal_mem_unmap(handle)')
    return text

def build():
    base=Q/'release2/24'
    out=Q/'dr24/24'
    assert sha(SYS/'lib64/libdcam_base.so')==PIN
    src=base/'quality24.so'
    rec=json.loads((base/'receipt.json').read_text())
    assert not rec['probe'] and sha(src)==rec['sha256'] and rec['sha256'].startswith('cbbb4858f9ae')
    out.mkdir(exist_ok=True,parents=True)
    (out/'resident.c').write_text(source((base/'resident.c').read_text()))
    cc,_,ld=[c[:] for c in rec['commands']]
    for cmd in (cc,ld):
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    ix=cc.index('-I')
    cc[ix:ix]=['-DX2V_BENCH_DR=1','-I',str(DR),'-I',str(SAMPLE)]
    cc[-3],cc[-1]=str(out/'resident.c'),str(out/'resident.o')
    sp.run(cc,check=True)
    assert ld[12]==str(base/'resident.o') and ld[-1]==str(src)
    ld[12:13]=[str(out/'resident.o'),str(RECORD/'metadata_binding.o'),str(RECORD/'metadata_sample.o')]
    dest=out/'quality24.so'
    ld[-1]=str(dest)
    sp.run(ld,check=True)
    old,after=elf_abi(src),elf_abi(dest)
    added=sorted(set(after[2])-set(old[2]))
    print('exports/dependencies',old[:2]==after[:2],'extra imports',added)
    assert old[:2]==after[:2] and not set(added)-{'dl_iterate_phdr','memcmp'}
    assert b'X2V_DR ' in dest.read_bytes() and b'X2V_DR ' not in src.read_bytes()
    receipt={**rec,'sha256':sha(dest),'tag':'dr24','metrology':True,'pinned':PIN,'commands':[cc,ld]}
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2))
    print(sha(dest),dest.stat().st_size)
if __name__=='__main__':build()
