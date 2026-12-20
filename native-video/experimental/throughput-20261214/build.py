"""Isolated D30 queue trial. Only build, never start a camera service."""
from pathlib import Path
import json, sys, subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/"local-verification/remaining-20261214"
sys.path.insert(0,str(HERE.parent/"quality-20261214"))
import make_quality as quality
from make_quality import one, sha, elf_abi

PINS={"slot":'bf2c0c36bcd64524e41cbcebd08230a99dc41773b44803a95a12e9c538aa21ab',
      "nrslot":'84199ca9e2758fcf5ef4ccd75b1a57a17363b192729f01d079490ac5253cdb94'}

def room(s):
    # The driver can hold three input images while we receive one more.
    # The extra software ticket is NOT another copy buffer for DNG.
    s=one(s,'geom.dst_stride_px * 2, 0, 0, 3, 3, 0, 1, 10u << 20',
            'geom.dst_stride_px * 2, 0, 0, 4, 3, 0, 1, 10u << 20')
    s=one(s,'int z = 0;\n            if (atomic_compare_exchange_strong(&S.slot[i].state',
        'int z = S.mode == MODE_PRR && i == BASE_SLOTS && !S.slot[i].data ? SLOT_ABSENT : 0;\n'
        '            if (atomic_compare_exchange_strong(&S.slot[i].state')
    release='atomic_store(&S.slot[k].state, 0);'
    assert s.count(release)==3
    s=s.replace(release,'atomic_store(&S.slot[k].state, S.slot[k].data ? 0 : SLOT_ABSENT);')
    assert '#define SRC_SLOTS 7' in s and '#define BASE_SLOTS 3' in s
    return s

def build(name):
    normal,j=quality.baseline(30)
    base=normal
    if name=='nrslot':
        base=quality.OUT/'fast4'/'30'
        j=json.loads((base/'receipt.json').read_text())
        assert j['probe'] is False and j['base']==PINS['slot']
    commands=j['commands']
    cc=next(z.copy() for z in commands if '-c' in z and Path(z[z.index('-c')+1]).name=='resident.c')
    ld=commands[-1].copy()
    ref=Path(ld[-1])
    assert sha(ref)==j['sha256']==PINS[name]
    out=OUT/name
    out.mkdir(exist_ok=True,parents=True)
    if (out/'staged').exists(): raise ValueError('sealed build')
    src=base/'resident.c'
    s=room(src.read_text())
    f=out/'resident.c'
    f.write_text(s)
    i=cc.index('-I'); cc[i:i]=['-I',str(base),'-I',str(normal)]
    cc[cc.index('-c')+1]=str(f)
    obj=cc[-1]
    assert Path(obj).name=='resident.o' and ld.count(obj)==1
    # The linker puts the full output path in .dynstr and its SysV hash
    # in the base version definition. Keep its length (and section VAs)
    # constant. Compare in memory only; never change an executable here.
    n=len(str(ref).encode())-len(str(out).encode())-1
    assert 5<=n<240
    checked=out/('v'*(n-3)+'.so')
    subprocess.run(ld[:-1]+[str(checked)],check=True,cwd=ROOT)
    from elftools.elf.elffile import ELFFile
    from elftools.elf.hash import ELFHashTable
    with checked.open('rb') as fd:
        ef=ELFFile(fd)
        start=ef.get_section_by_name('.gnu.version_d')['sh_offset']+8
        assert ef.get_section_by_name('.dynstr').data().count(str(checked).encode())==1
    a=checked.read_bytes()
    b=ref.read_bytes()
    for data,p in ((a,checked),(b,ref)):
        assert int.from_bytes(data[start:start+4],'little')==ELFHashTable.elf_hash(str(p).encode())
    assert one(a[:start]+b[start:start+4]+a[start+4:],str(checked).encode(),str(ref).encode())==b
    checked.unlink()
    cc[-1]=str(out/'resident.o'); ld[ld.index(obj)]=cc[-1]
    target=out/'quality30.so'
    ld[-1]=str(target)
    subprocess.run(cc,check=True,cwd=ROOT)
    subprocess.run(ld,check=True,cwd=ROOT)
    assert elf_abi(target)==elf_abi(ref)
    assert sha(target)!=sha(ref) and b'/quality.bin' not in target.read_bytes()
    receipt=dict(version=name,base=j['sha256'],source=sha(src),candidate=sha(f),sha256=sha(target),
        frame_inputs=4,stream_pairs=3,prr_tickets=4,nr=(name=='nrslot'),elf_abi_match=True,
        commands=[cc,ld])
    (out/'receipt.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(name,receipt['sha256'][:16],target.stat().st_size)

if __name__=='__main__':
    for key in PINS: build(key)
