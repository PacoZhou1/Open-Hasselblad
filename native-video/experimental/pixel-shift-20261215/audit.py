"""Local only: read geometry, exported API names, and bounded data tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib,json,subprocess,re,sys
import tifffile as tf
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
RAW=ROOT/'native-video/outputs/highres-source-20261011'
SYS=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
HASH='88268bf29f50b0dac35de1e0c08098d3a52444a52310525ffba12aa5b4fcd506'
def inspect(path):
    with tf.TiffFile(path) as f:
        assert f.byteorder=='<' and f.pages[0].tags[272].value=='X2D II 100C'
        pages=list(f.pages)
        pages.extend(sub for pg in list(pages) if pg.pages for sub in pg.pages)
        raw,=[pg for pg in pages if int(pg.photometric)==32803]
        assert raw.shape==(8842,11904) and int(raw.compression)==1 and raw.bitspersample==16
        t=lambda key:raw.tags[key].value
        assert t(50719)==(128,96) and t(50720)==(11656,8742)
        assert len(raw.dataoffsets)==len(raw.databytecounts)==1
        assert raw.databytecounts[0]==11904*8842*2
        assert raw.dataoffsets[0]+raw.databytecounts[0]<=path.stat().st_size
        return dict(shape=raw.shape,crop=t(50719),active=t(50720),black=t(50714),white=t(50717),cfa_tag=33422 in raw.tags)

def symbols():
    info={}
    for file in ('libdsp_frwk.so','libdcam_pp.so','libdcam_pp_base.so','librcam.so','libaaa.so'):
        with (SYS/file).open('rb') as h:
            names=[z.name for z in ELFFile(h).get_section_by_name('.dynsym').iter_symbols()
                   if z.name and z['st_shndx']!='SHN_UNDEF']
            info[file]=dict(defined=len(names),examples=[n for n in names if n in (
                'ss_dsp_res_alloc','ss_icc_get_dsp_loading','pp_start_dsp_session','pp_stop_dsp_session',
                'rdns','rdns_init','rdns_adj','rdns_deinit')],hints=[n for n in names if re.search(
                r'pix(el)?.?shift|multi.?shot|stack.?raw|super.?res|merge.?raw|raw.?merge',n,re.I)])
    # A name match alone is not a DSP or fusion path.
    import capstone
    with (SYS/'libdcam_pp.so').open('rb') as b:
        e=ELFFile(b)
        fn=e.get_section_by_name('.dynsym').get_symbol_by_name('raw_merge')[0]
        b.seek(next(e.address_offsets(fn['st_value'])))
        code=b.read(fn['st_size'])
    cpu=capstone.Cs(capstone.CS_ARCH_ARM64,capstone.CS_MODE_ARM)
    ops=list(cpu.disasm(code,0))
    assert len(ops)*4==len(code)==344
    assert sum(x.mnemonic=='st2' for x in ops)==2
    assert not any(x.mnemonic in ('bl','blr','svc') for x in ops)
    info['libdcam_pp.so']['raw_merge_review']=dict(bytes=len(code),ops=len(ops),
       pairs=2,direct_calls=0,observed='four plane loads, interleaved store to two adjacent rows')
    return info

def run():
    assert hashlib.sha256((HERE/'vendor/six_row_kernel.h').read_bytes()).hexdigest()==HASH
    geometries=[inspect(p) for p in sorted(RAW.glob("still-reference-*/B*.3FR"))]
    assert len(geometries)>=2
    results=[]
    with TemporaryDirectory() as td:
        exe=Path(td)/'probe'
        for flags,args in [(['-fsanitize=address,undefined','-fno-sanitize-recover=all','-O1'],[]),
                           (['-O3'],['full'])]:
            subprocess.run(['clang','-Wall','-Wextra','-Werror','-std=c11',*flags,
                           HERE/'probe.c',HERE/'auto6.c','-o',exe],check=True)
            stdout=subprocess.check_output([exe,*args],text=True)
            print(stdout.strip())
            results.append(re.sub(r', [0-9.]+ seconds host CPU.*','',stdout.strip()))
    doc={'scope':'geometry only on two physical stills; synthetic merge only; no device capture',
         'firmware':'1.3.16.2','inputs':geometries,'exports':symbols(),'tests':results}
    (HERE/'evidence.json').write_text(json.dumps(doc,indent=2)+'\n')

if __name__=='__main__':run()
