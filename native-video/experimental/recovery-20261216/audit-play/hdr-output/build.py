"""Build a local macOS harness and an uninstalled AArch64 diagnostic PIE."""
from pathlib import Path
import hashlib,json,os,subprocess,sys
from elftools.elf.elffile import ELFFile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
E=ROOT/'local-verification/recovery-20261216'
SRC=E/'player-detail/src'
OUT=E/'audit-play/hdr-output'
OUT.mkdir(parents=True,exist_ok=True)
os.environ.update(TMPDIR=str(OUT),CLANG_MODULE_CACHE_PATH=str(OUT/'modules'),
    ZIG_LOCAL_CACHE_DIR=str(OUT/'zig-local'),ZIG_GLOBAL_CACHE_DIR=str(OUT/'zig-global'))
COMMON=[HERE/'hdr_frame.c',HERE/'single.c',HERE/'publish.c',SRC/'prr_view.c',SRC/'oem_spotmap.c']
FLAGS=['-O2','-std=c11','-Wall','-Wextra','-Werror','-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA','-I',SRC]
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def invoke(args):subprocess.run(args,check=True,cwd=OUT,timeout=45)
def host(san):
    out=OUT/('frame_san' if san else 'frame')
    more=['-fsanitize=address,undefined','-fno-sanitize-recover=all','-g'] if san else []
    invoke(['clang',*FLAGS,'-D_DARWIN_C_SOURCE',*more,*COMMON,'-o',out])
    return digest(out)
def target():
    folder=next((ROOT/'resources/extracted').glob('X2DII_100C_v1_3_16_2*/system/lib64'))
    libs=[folder/(name+'.so') for name in ('libc','libm','libduml_util','libduml_hal','libduml_vcodec')]
    inputs=COMMON+[SRC/(f+'.c') for f in ('prr_hal','prr_dec','prr_movr','start')]
    objects=[]
    for f in inputs:
        obj=OUT/(f.stem+'.o')
        invoke([sys.executable,'-m','ziglang','cc','-target','aarch64-linux-gnu',*FLAGS,
            '-fPIE','-DX2V_ANDROID','-D_GNU_SOURCE','-fno-builtin-memcmp','-fno-stack-protector',
            '-ffunction-sections','-fdata-sections','-include',SRC/'android_errno.h','-c',f,'-o',obj])
        objects.append(obj)
    exe=OUT/'x2v_hdr_single'
    invoke([sys.executable,'-m','ziglang','ld.lld','-m','aarch64linux','-pie','--gc-sections',
        '--strip-all','--entry=_start','--dynamic-linker=/system/bin/linker64','--allow-shlib-undefined',
        '-z','now','-z','relro',*objects,*libs,'-o',exe])
    symbols={}
    for f in libs:
        with f.open('rb') as fh:
            for x in ELFFile(fh).get_section_by_name('.dynsym').iter_symbols():
                if x.name and x['st_shndx']!='SHN_UNDEF':symbols.setdefault(x.name,f.name)
    with exe.open('rb') as fh:
        e=ELFFile(fh)
        assert e.header['e_machine']=='EM_AARCH64'
        imports=sorted(x.name for x in e.get_section_by_name('.dynsym').iter_symbols()
                       if x.name and x['st_shndx']=='SHN_UNDEF')
        assert set(imports)<=symbols.keys(),set(imports)-symbols.keys()
        assert 'duss_hal_msdec_decstrm' in imports and '__errno_location' not in imports
        assert next(x.get_interp_name() for x in e.iter_segments() if x['p_type']=='PT_INTERP')=='/system/bin/linker64'
    return dict(sha256=digest(exe),size=exe.stat().st_size,imports={k:symbols[k] for k in imports})
if __name__=='__main__':
    report=json.loads((SRC.parent/'receipt.json').read_text())
    assert report['matched'] and all(digest(SRC/k)==v for k,v in report['sources'].items())
    assert digest(SRC/'display_shoulder.h')==report['display_hash']
    doc=dict(b5=report['sha256'],sources={p.name:digest(p) for p in [*COMMON,HERE/'hdr_frame.h',SRC/'display_dpc.h',SRC/'display_shoulder.h']},
             host=host(False),san=host(True),target=target(),installed=False)
    (OUT/'build.json').write_text(json.dumps(doc,indent=2)+'\n')
    print('Built Mac, ASan/UBSan, AArch64; resolved imports:',len(doc['target']['imports']))
