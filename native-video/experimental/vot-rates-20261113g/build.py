"""Isolated VOT ports onto each rate's existing G recording objects; no device I/O."""
from pathlib import Path
import hashlib, json, shutil, subprocess
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent; ROOT=HERE.parents[2]
BASE=ROOT/'native-video/experimental/x2v-touch-tracking-20261110'
AB=BASE/'bfm-ab/build'
AE=ROOT/'local-verification/af-loss-mf-20261111/ae-cache'
MF=ROOT/'local-verification/af-loss-mf-20261111/mf-guard'
FW=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
sha=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()

def symbols(path):
    with path.open('rb') as f:
        elf=ELFFile(f); s=elf.get_section_by_name('.dynsym')
        imports={x.name for x in s.iter_symbols() if x.name and x['st_shndx']=='SHN_UNDEF'}
        exports={x.name for x in s.iter_symbols() if x.name and x['st_shndx']!='SHN_UNDEF' and x['st_info']['bind']=='STB_GLOBAL'}
        return imports,exports

def once(text,old,new):
    assert text.count(old)==1,(old,text.count(old));return text.replace(old,new,1)

def section(text,name):
    head='['+name+']';start=text.index(head);end=text.find('\n[',start+len(head))
    return text[start:] if end<0 else text[start:end]

def build_rate(rate):
    out=HERE/str(rate);out.mkdir(exist_ok=False)
    source=BASE/f'build-g/{rate}';recipe=json.loads((source/'receipt.json').read_text())
    gate=(BASE/'bfm-ab/session_gate.c').read_text()
    graph=f'mode21-{"c" if rate==25 else "d"}{rate}'
    adapter=f'mode21-{"c" if rate==25 else "d"}-{rate}fps'
    gate=once(gate,'"mode21-c24"','"'+graph+'"')
    gate=once(gate,'"mode21-c-24fps"','"'+adapter+'"')
    assert gate.count('24.0f')==2
    gate=gate.replace('24.0f',str(rate)+'.0f')
    (out/'session_gate.c').write_text(gate)
    compile_cmd=recipe['commands'][8].copy()
    assert compile_cmd[-3].endswith('/session_gate.c')
    compile_cmd[-3]=str(out/'session_gate.c');compile_cmd[-1]=str(out/'8-session_gate.c.o')
    subprocess.run(compile_cmd,check=True,capture_output=True)

    version_map=HERE/'versions.map'
    if not version_map.exists():shutil.copyfile(AB/'versions.map',version_map)
    assert version_map.read_bytes()==(AB/'versions.map').read_bytes()
    link=recipe['commands'][-1].copy()
    old_objects=[Path(x) for x in link if x.endswith('.o')]
    substitutions={str(source/'8-session_gate.c.o'):str(out/'8-session_gate.c.o'),
                   str(source/'3-preview_exposure_runtime.c.o'):str(AE/'preview_exposure_runtime.receipt.o')}
    link=[substitutions.get(x,x) for x in link]
    for i,x in enumerate(link):
        if x.startswith('-Wl,--version-script='):link[i]='-Wl,--version-script='+str(version_map)
    roi=AB/'26-af_roi_diagnostics.c.o';assert roi.exists()
    after=max(i for i,x in enumerate(link) if x.endswith('.o'))+1
    link.insert(after,str(roi));library=out/f'libx2v_vot{rate}_20261113g.so';link[-1]=str(library)
    subprocess.run(link,check=True,capture_output=True)
    old_imports,old_exports=symbols(source/'libx2v_prr_resident.so')
    ab_imports,_=symbols(AB/'libx2v_prr_resident.so')
    new_imports,new_exports=symbols(library)
    assert old_exports<=new_exports,sorted(old_exports-new_exports)
    assert new_imports<=old_imports|ab_imports|{'x2v_ae_cached_words'},sorted(new_imports-old_imports-ab_imports-{'x2v_ae_cached_words'})

    pinned=BASE/f'copy-lowrate-g-{rate}'
    sp=(pinned/'imx861bqr_hb722.sp').read_text()
    # Exact single custom-child priority delta already proven on the E graph.
    expected=(BASE/'copy-lowrate-g-25/imx861bqr_hb722.sp').read_text()
    assert sp==expected
    sp=(ROOT/'native-video/experimental/x2v-touch-tracking-20261113-aecache-c-trial/imx861bqr_hb722.sp').read_text()
    (out/'imx861bqr_hb722.sp').write_text(sp)
    json.loads(sp)
    original=(pinned/'imx861bqr_hb722.conf').read_text()
    conf=once(original,'vot_copy = need_memcpy=1;x_begin=0;y_begin=0;crop_mode=no_crop:[0,0,1300,970];',
                       'vot_copy = need_memcpy=1;x_begin=10;y_begin=4;crop_mode=no_crop:[0,0,1280,960];')
    conf=once(conf,'send_fps=10;','send_fps='+str(rate)+';')
    before=section(conf,'normal_liveview_raw_calib:liveview_ml')
    after=once(before,'res = 1300,970','res = 1280,960')
    after=once(after,'fps = DCAM_FPS_1000','fps = DCAM_FPS_'+str(rate*100))
    conf=once(conf,before,after)
    for name in ['basic','liveview','liveview_raw','map0','tplgy_map']:
        assert section(original,'normal_liveview_raw_calib:'+name)==section(conf,'normal_liveview_raw_calib:'+name),name
    (out/'imx861bqr_hb722.conf').write_text(conf)
    backup=once(conf,'send_fps='+str(rate)+';','send_fps=24;')
    child=section(backup,'normal_liveview_raw_calib:liveview_ml')
    backup=once(backup,child,once(child,'fps = DCAM_FPS_'+str(rate*100),'fps = DCAM_FPS_2400'))
    (out/'imx861bqr_hb722-ml24.conf').write_text(backup)
    return {'fps':rate,'graph':graph,'adapter':adapter,'library':str(library),
            'library_sha256':sha(library),'base_recording_objects':str(source),
            'unchanged_object_count':len(old_objects)-2,
            'changed_objects':['8-session_gate.c.o','3-preview_exposure_runtime.c.o'],
            'added_object':str(roi),'new_exports':sorted(new_exports-old_exports),
            'new_imports':sorted(new_imports-old_imports),'commands':[compile_cmd,link],
            'ML_child':{'requested_fps':rate,'delivered_fps':None,'crop':[10,4,1280,960]},
            'recording_parent_sections_unchanged':True,'camera_executed':False}

rates=[build_rate(25),build_rate(30)]
scope='''#ifndef X2V_RATE_GUARD_SCOPE_H
#define X2V_RATE_GUARD_SCOPE_H
#include <string.h>
static inline int x2v_rate_pair(const char *g,const char *a) {
 return g && a && ((!strcmp(g,"mode21-c24") && !strcmp(a,"mode21-c-24fps")) ||
                   (!strcmp(g,"mode21-c25") && !strcmp(a,"mode21-c-25fps")) ||
                   (!strcmp(g,"mode21-d30") && !strcmp(a,"mode21-d-30fps")));
}
#endif
'''
(HERE/'scope.h').write_text(scope);shutil.copyfile(MF/'policy.h',HERE/'policy.h')
guard=(MF/'mf_child_guard.c').read_text()
guard=once(guard,'#include "policy.h"','#include "policy.h"\n#include "scope.h"')
guard=once(guard,'g && a && !strcmp(g,"mode21-c24") && !strcmp(a,"mode21-c-24fps") && file_is_up()',
                 'x2v_rate_pair(g,a) && file_is_up()')
guard=guard.replace('Loaded only into the owned 24 fps source','Loaded only into an exactly paired owned 24/25/30 fps source')
(HERE/'mf_child_guard.c').write_text(guard)
cc=[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc','-target','aarch64-linux-gnu','-std=c11','-Wall','-Wextra','-Werror',
    '-fPIC','-O2','-fno-stack-protector','-mno-outline-atomics','-c',str(HERE/'mf_child_guard.c'),'-o',str(HERE/'mf_child_guard.o')]
subprocess.run(cc,check=True,capture_output=True)
guard_so=HERE/'libx2v_mfguard_rates_20261113g.so'
ld=[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc','-target','aarch64-linux-gnu','-nostdlib','-shared','-Wl,--strip-all','-Wl,--allow-shlib-undefined',
    str(HERE/'mf_child_guard.o'),str(AE/'ae_cache_interpose.o'),str(FW/'libc.so'),str(FW/'libdl.so'),'-o',str(guard_so)]
subprocess.run(ld,check=True,capture_output=True)
old_guard=ROOT/'native-video/experimental/x2v-touch-tracking-20261111-mfguard-i-trial/libx2v_mfguard_20261111mfi.so'
assert symbols(old_guard)==symbols(guard_so),'guard import/export ABI changed'
receipt={'rates':rates,'guard':str(guard_so),'guard_sha256':sha(guard_so),'guard_commands':[cc,ld],
         'guard_import_export_unchanged':True,'camera_executed':False,'installed':False}
(HERE/'receipt.json').write_text(json.dumps(receipt,ensure_ascii=False,indent=2)+'\n')
print(json.dumps({'libraries':[r['library'] for r in rates],'guard':str(guard_so),'camera_executed':False}))
