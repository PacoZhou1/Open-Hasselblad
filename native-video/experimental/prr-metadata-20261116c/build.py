from pathlib import Path
import json,subprocess
from elftools.elf.elffile import ELFFile

HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
G=ROOT/'native-video/experimental/x2v-touch-tracking-20261110/build-g'
RATES=ROOT/'native-video/experimental/vot-rates-20261113g'
B=ROOT/'native-video/experimental/exposure-ui-20261116b'
FW=ROOT/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64'
def once(s,a,b):
    assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
def run(c):
    p=subprocess.run(c,capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stdout+p.stderr)
    return c

with (FW/'libaaa.so').open('rb') as f:
    e=ELFFile(f);sym=next(s for s in e.get_section_by_name('.dynsym').iter_symbols() if s.name=='get_scene_awb_context');addr=sym.entry.st_value
    assert sym.entry.st_size==16
    seg=next(s for s in e.iter_segments() if s['p_type']=='PT_LOAD' and s['p_vaddr']<=addr<s['p_vaddr']+s['p_filesz'])
    f.seek(seg['p_offset']+addr-seg['p_vaddr']);pin=f.read(16)
(HERE/'native_wb_pin.h').write_text('static const unsigned char x2v_get_awb_context_pin[16] = {'+','.join(hex(x) for x in pin)+'};\n')

base_recipe=json.loads((G/'25/receipt.json').read_text());base=Path(base_recipe['commands'][24][-3]).parent
h=(base/'prr_mov.h').read_text();h=once(h,'#include <stdint.h>','#include <stdint.h>\n#include "prr_camera_meta.h"')
h=once(h,'    int iso;','    int iso;\n    struct prr_camera_meta camera_meta;')
h=once(h,'int prr_mov_close(struct prr_mov *m);','int prr_mov_close(struct prr_mov *m);\nvoid prr_mov_set_camera_meta(struct prr_mov *m,const struct prr_camera_meta *meta);')
(HERE/'prr_mov.h').write_text(h)
c=(base/'prr_mov.c').read_text();c=once(c,'#include <string.h>','#include <string.h>\n#include <stdio.h>')
c=once(c,'static void build_moov(const struct prr_mov *m, struct buf *b)','#include "mov_camera_meta.inc"\n\nstatic void build_moov(const struct prr_mov *m, struct buf *b)')
c=once(c,'    close_box(b, moov);','    camera_meta_box(b,&m->camera_meta);\n    close_box(b, moov);')
(HERE/'prr_mov.c').write_text(c)

guard=(B/'ae_cache_interpose.c').read_text()
extra='''
static _Atomic uint64_t prr_iso_words,prr_meta_at;
static _Atomic uint32_t prr_shutter_bits,prr_meta_seq;
static atomic_flag prr_meta_writer=ATOMIC_FLAG_INIT;
static void prr_copy_ae(const void *out,uint64_t now) {
    if (atomic_flag_test_and_set_explicit(&prr_meta_writer,memory_order_acquire)) return;
    uint32_t video,still,shutter;
    memcpy(&video,(const char*)out+0x78,4);memcpy(&still,(const char*)out+0x1100,4);
    memcpy(&shutter,(const char*)out+0x68,4);
    atomic_fetch_add_explicit(&prr_meta_seq,1,memory_order_acq_rel);
    atomic_store_explicit(&prr_iso_words,((uint64_t)still<<32)|video,memory_order_relaxed);
    atomic_store_explicit(&prr_shutter_bits,shutter,memory_order_relaxed);
    atomic_store_explicit(&prr_meta_at,now,memory_order_relaxed);
    atomic_fetch_add_explicit(&prr_meta_seq,1,memory_order_release);
    atomic_flag_clear_explicit(&prr_meta_writer,memory_order_release);
}
int x2v_prr_cached_ae(uint32_t out[3]) {
    if (!out) return EINVAL;
    for (unsigned i=0;i<2;i++) {
        uint32_t seq=atomic_load_explicit(&prr_meta_seq,memory_order_acquire);
        if (seq&1) continue;
        uint64_t words=atomic_load_explicit(&prr_iso_words,memory_order_relaxed);
        uint64_t at=atomic_load_explicit(&prr_meta_at,memory_order_relaxed),now=monotonic_ns();
        uint32_t shutter=atomic_load_explicit(&prr_shutter_bits,memory_order_relaxed);
        if (seq!=atomic_load_explicit(&prr_meta_seq,memory_order_acquire)) continue;
        if (!at || !now || now<at || now-at>300000000ull) return EAGAIN;
        out[0]=(uint32_t)words;out[1]=(uint32_t)(words>>32);out[2]=shutter;return 0;
    }
    return EAGAIN;
}
'''
guard=once(guard,'#include "meter_publisher.h"',extra+'\n#include "meter_publisher.h"')
guard=once(guard,'                meter_copy_native(out,calls,now);','                meter_copy_native(out,calls,now);\n                prr_copy_ae(out,now);')
(HERE/'ae_cache_interpose.c').write_text(guard)
receipt=json.loads((B/'build-receipt.json').read_text());cc=receipt['commands'][0].copy();cc[-3]=str(HERE/'ae_cache_interpose.c');cc[-1]=str(HERE/'ae_cache_interpose.o');cc[-3:-3]=['-I',str(B)];run(cc)
ld=receipt['commands'][1].copy();ld=[str(HERE/'ae_cache_interpose.o') if x==str(B/'ae_cache_interpose.o') else x for x in ld];ld[-1]=str(HERE/'libx2v_mfguard_meta_20261116c.so');run(ld)
result={'guard_commands':[cc,ld],'rates':[],'device_executed':False}
for rate in (24,25,30):
    dest=HERE/str(rate);dest.mkdir(exist_ok=True)
    if rate==24:
        source=ROOT/'native-video/experimental/x2v-touch-tracking-20261110/bfm-ab/build'
        recipe=json.loads((source/'receipt.json').read_text())
        current=json.loads((ROOT/'local-verification/af-loss-mf-20261111/ae-cache/resident-candidate-receipt.json').read_text())
        base_link=current['commands'][-1]
        base_library=current['output']
    else:
        source=G/str(rate);recipe=json.loads((source/'receipt.json').read_text())
        current=next(r for r in json.loads((RATES/'receipt.json').read_text())['rates'] if r['fps']==rate)
        base_link=current['commands'][-1];base_library=current['library']
    def compile_for(filename):
        found=[c for c in recipe['commands'] if '-c' in c and Path(c[-3]).name==filename]
        assert len(found)==1,(rate,filename,len(found))
        return found[0]
    resident_cc=compile_for('resident.c');vrec_cc=compile_for('vrec.c');mov_cc=compile_for('prr_mov.c')
    assert Path(mov_cc[-3]).read_text()==(base/'prr_mov.c').read_text()
    assert Path(mov_cc[-3]).with_suffix('.h').read_text()==(base/'prr_mov.h').read_text()
    src=Path(resident_cc[-3]);text=src.read_text()
    text=once(text,'static struct prr_meta clip_meta;','static struct prr_meta clip_meta;\n#include "prr_camera_meta.h"\nstatic struct prr_camera_meta clip_camera;')
    marker='''    fprintf(stderr, "X2V_RESIDENT awb wb_red=%.3f wb_blue=%.3f%s ms=%u\\n",'''
    insert='''    int native_rc=x2v_capture_camera_meta(&clip_camera);
    clip_meta.cct=0; /* Unknown on fallback; never label the calibration CCT as as-shot. */
    if (!native_rc) {
        as_shot[0]=clip_camera.red;as_shot[1]=clip_camera.blue;
        clip_meta.wb_red=clip_camera.red;clip_meta.wb_blue=clip_camera.blue;
        clip_meta.cct=(uint16_t)clip_camera.cct;
    }
    fprintf(stderr,"X2V_PRR_METADATA valid=%u rc=%d iso=%u video_iso=%u cct=%u tint=%d wb=%.5f,%.5f points=%u\\n",
        clip_camera.valid,native_rc,clip_camera.iso,clip_camera.video_iso,clip_camera.cct,clip_camera.tint,clip_camera.red,clip_camera.blue,clip_camera.count);
'''
    text=once(text,marker,insert+marker)
    text=once(text,'    atomic_store(&S.gain_first, 1.0f);','    memset(&clip_camera,0,sizeof clip_camera);\n    atomic_store(&S.gain_first, 1.0f);')
    text=once(text,'    if (prr_mov_close(&S.mov) && !e) e = EIO;','    prr_mov_set_camera_meta(&S.mov,&clip_camera);\n    if (prr_mov_close(&S.mov) && !e) e = EIO;')
    (dest/'resident.c').write_text(text)
    commands=[];substitutions={}
    for oldcmd,newsrc,name in ((resident_cc,dest/'resident.c','resident.o'),(vrec_cc,Path(vrec_cc[-3]),'vrec.o'),(mov_cc,HERE/'prr_mov.c','prr_mov.o'),(mov_cc,HERE/'native_camera_meta.c','native_camera_meta.o')):
        cmd=oldcmd.copy();oldsource=cmd[-3];oldobj=cmd[-1];cmd[-3]=str(newsrc);cmd[-1]=str(dest/name)
        cmd[cmd.index('-I'):cmd.index('-I')]=['-I',str(HERE),'-I',str(src.parent)]
        commands.append(run(cmd))
        if name!='native_camera_meta.o':substitutions[oldobj]=str(dest/name)
    link=[substitutions.get(x,x) for x in base_link]
    index=max(i for i,x in enumerate(link) if x.endswith('.o'))+1;link.insert(index,str(dest/'native_camera_meta.o'))
    link[-1]=str(dest/f'libx2v_vot{rate}_meta_20261116c.so');commands.append(run(link))
    result['rates'].append(dict(fps=rate,library=link[-1],commands=commands,base=base_library,changed_units=['resident','vrec (MOV struct ABI only)','prr_mov','native_camera_meta']))
(HERE/'build-receipt.json').write_text(json.dumps(result,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
print(json.dumps({'guard':ld[-1],'libraries':[r['library'] for r in result['rates']]}))
