"""Offline A9 CPU rendering A/B. Invoke with .venv/bin/python -B."""
from pathlib import Path
import hashlib, json, os, struct, subprocess, sys
from draw8_report import report
from draw8 import HERE, adapt

LOCAL=HERE.parents[3]/'local-verification'
SRC=LOCAL/'recovery-20261216/player-motion/src'
OUT=LOCAL/'recovery-20261216/audit-play/draw8'
MATCH='--match' in sys.argv
if MATCH:
    sys.path.insert(0,str(HERE.parent/'audit-hdr'))
    import motion_match
    OUT=OUT/'motion-match'
OUT.mkdir(exist_ok=True,parents=True)
os.environ['TMPDIR']=str(OUT)
os.environ['CLANG_MODULE_CACHE_PATH']=str(OUT/'modules')
flags=['-std=c11','-O2','-Wall','-Wextra','-Werror','-pthread',
       '-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA']
samples=['false-colour-20261110/frame0-linear.u16',
         'video-tools-20261110/exposure/a400/raw.u16',
         'video-tools-20261110/exposure/m6400/raw.u16',
         'incident-20261110/exposure/ev0.u16','incident-20261110/frames/f24_ev2.u16',
         'incident-20261110/frames/f24_ev0.u16']
digest=lambda b:hashlib.sha256(b).hexdigest()
def sources():
    report=json.loads((SRC.parent/'receipt.json').read_text())
    assert report['compact'] and report['guard'] and report['pair']
    assert all(digest((SRC/k).read_bytes())==v for k,v in report['sources'].items())
    assert digest((SRC/'display_shoulder.h').read_bytes())==report['display_hash']
    c=(SRC/'prr_play.c').read_text()
    render=c[c.index('struct render_job {'):c.index('static void *read_fn')]
    harness=(HERE/'test_draw8.c').read_text().replace('/* @A9_RENDER@ */',render)
    (OUT/'test.c').write_text(harness)
    view=(SRC/'prr_view.c').read_text()
    for label in ('base','trial'):
        s=adapt(view,enabled=label=='trial')
        if MATCH:
            assert report['display_hash']==motion_match.SHOULDER
            s=motion_match.transform(s)
            assert s.count('match_near_top8_group(v,base+8*x,sp,o,q4)')==1
        (OUT/('prr_view.c' if label=='trial' else 'reference.c')).write_text(s)
        head='#define prr_view_rows '+label+'_rows\n'
        if label=='trial':head+='#define prr_view_setup trial_setup\n'
        suffix='''
#include "display_dpc.h"
void LABEL_map(const uint32_t *sites,size_t count) {
    display_map.count=count;
    memcpy(display_map.sites,sites,count*sizeof *sites);
}
unsigned LABEL_fix(const struct prr_view *v,const struct prr_dec *d,uint8_t *rgb) {
    return repair_display(v,d,rgb,&display_map);
}
'''
        (OUT/(label+'.c')).write_text(head+s+suffix.replace('LABEL',label))
    return report

def inputs():
    sites=sorted(set(json.loads((LOCAL/'shutter-20261213/private/col-projected.json').read_text())[0]))
    assert len(sites)==5091
    body=bytearray(struct.pack('<I'+'I'*len(sites),len(sites),*sites))
    hashes=[]
    for name in samples:
        frame=(LOCAL/name).read_bytes()
        assert len(frame)==3888*2912*2
        hashes.append(digest(frame));body.extend(frame)
    return body,hashes

def invoke(mode,body):
    exe=OUT/mode
    san=['-g','-fsanitize=address,undefined','-fno-sanitize-recover=all'] if mode=='check' else []
    subprocess.run(['clang',*flags,*san,'-I',SRC,OUT/'base.c',OUT/'trial.c',OUT/'test.c',
                    SRC/'oem_spotmap.c','-o',exe],check=True)
    return subprocess.run([exe,mode],input=body,stdout=subprocess.PIPE,check=True).stdout.decode().strip()

def crosscheck():
    from elftools.elf.elffile import ELFFile
    os.environ.update(ZIG_LOCAL_CACHE_DIR=str(OUT/'zig-local'),ZIG_GLOBAL_CACHE_DIR=str(OUT/'zig-global'))
    target=[sys.executable,'-m','ziglang','cc','-target','aarch64-linux-gnu',
            '-std=c11','-O2','-Wall','-Wextra','-Werror','-fPIE','-DX2V_ANDROID','-D_GNU_SOURCE',
            '-fno-builtin-memcmp','-fno-stack-protector','-ffunction-sections','-fdata-sections',
            '-include',SRC/'android_errno.h','-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA','-I',SRC]
    docs={}
    for tag,f in [('base',OUT/'reference.c'),('trial',OUT/'prr_view.c')]:
        obj=OUT/(tag+'.o')
        subprocess.run([*target,'-c',f,'-o',obj],check=True)
        subprocess.run([*target,'-S',f,'-o',OUT/(tag+'.s')],check=True)
        with obj.open('rb') as fh:
            elf=ELFFile(fh)
            syms=elf.get_section_by_name('.symtab')
            docs[tag]=dict(arch=elf.header['e_machine'],
                undefined=sorted(x.name for x in syms.iter_symbols() if x.name and x['st_shndx']=='SHN_UNDEF'),
                exports=sorted(x.name for x in syms.iter_symbols() if x['st_info']['bind']=='STB_GLOBAL' and x['st_shndx']!='SHN_UNDEF'),
                text_bytes=sum(s['sh_size']for s in elf.iter_sections() if s.name.startswith('.text.')),
                sha256=digest(f.read_bytes()))
    for key in ('arch','undefined','exports'):assert docs['base'][key]==docs['trial'][key]
    assert docs['trial']['arch']=='EM_AARCH64'
    (OUT/'target.json').write_text(json.dumps(docs,indent=2)+'\n')
    return docs

if __name__=='__main__':
    src=sources()
    target=crosscheck()
    data,hashes=inputs()
    clean=invoke('check',data)
    print('AddressSanitizer + UndefinedBehaviorSanitizer:',clean,flush=True)
    (OUT/'sanitizers.json').write_text(json.dumps(dict(check=clean,frame_hashes=hashes,
        player=src['sha256'],reference=target['base']['sha256'],trial=target['trial']['sha256'],
        motion_match=MATCH,flags=flags),indent=2)+'\n')
    if '--check' in sys.argv:sys.exit()
    raw=invoke('bench',data)
    (OUT/'paired.csv').write_text('section,threads,round,sample,trial_first,a9_ns,candidate_ns,a9_draw_ns,candidate_draw_ns,repairs,a9_cpu_ns,candidate_cpu_ns\n'+raw+'\n')
    report(OUT)
