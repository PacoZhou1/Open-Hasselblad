"""Local-only builder: full-height MODE21 G50, 13b compatible control ABI.
No boot files, published profiles, or camera / persistent preferences touched.
"""
import argparse, json, hashlib, re, shutil, struct, subprocess, sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/full50-20261214'
EXP=HERE.parent
BASE=ROOT/'local-verification/quality-20261212/build-xqkdmteu/30'
OLD=EXP/'rx-prr-explore-g50pipe-20261015'
B=EXP/'x2v-touch-tracking-20261110/build-g/30'
SNAP=B/'input-snapshot/native-video/experimental'
RX=SNAP/'x2v-bugfix-20261110/rx30tools'
FUS=EXP/'30fps-fix-20261117h/histogram/fused-prototype-i'
INIT=EXP/'30fps-init-fix-20261117l'
CFG=ROOT/'releases/x2v-20261116b/files/blackbox/x2v-vot-rates-20261113g/30'
sys.path.insert(0,str(EXP/'standby-usb-noise-20261209/dpc'))
from build_multirate_oem_candidate import elf_abi, one, sha

def verified(f,h):
    if sha(f)!=h: raise ValueError(f'input changed: {f}')
    return f

def rows(f):
    return [bytes(int(x,16) for x in re.findall('0x[0-9a-f]+',r)) for r in re.findall(r'\{([^{}]+)\}',f.read_text())]

def inputs(out,buffers,monitor):
    old=OLD/'adapter/target_rows.h'
    verified(old,'1c6398d96af6c018a6bb86593aa8230e7328ec8a0987bf739f8aee8698f67f63')
    a=rows(RX/'adapter/target_rows.h')
    b=rows(old)
    assert len(a)==len(b)==8 and all(len(x)==132 for x in a+b)
    assert a[1:4]==b[1:4] and a[5:]==b[5:]
    assert a[0][76:]==b[0][76:] and a[4][:76]==b[4][:76] and a[4][80:]==b[4][80:]
    assert struct.unpack_from('<6I',b[0],64)==(20,36000000,240,1,1,3000)
    assert struct.unpack_from('<I',b[4],76)[0]==5000
    shutil.copy2(old,out/'target_rows.h')
    shutil.copy2(RX/'adapter/target_descriptor.c',out/'target_descriptor.c')
    fg=(INIT/'fps_guard_session.c').read_text()
    assert fg.count('ratio[2]={30,1}')==2
    fg=fg.replace('ratio[2]={30,1}','ratio[2]={50,1}').replace('driver=18','driver=20').replace('applied=30/1','applied=50/1')
    (out/'fps_guard_session.c').write_text(fg)
    c=verified(CFG/'imx861bqr_hb722.conf','b6ccda058a0d8f31dfde9db3d6ae2c6610f766d17f677ace1f9c74b7cbfb5992').read_text()
    prefix,block=c.split('[normal_liveview_raw_calib:basic]')
    assert block.count('DCAM_FPS_3000')==4
    block=block.replace('DCAM_FPS_3000','DCAM_FPS_5000')
    if monitor==25:
        # Leave sensor and RAW producer clocks untouched.
        for port in ('liveview','liveview_ml'):
            head='[normal_liveview_raw_calib:'+port+']'
            first,tail=block.split(head)
            section,sep,rest=tail.partition('\n[')
            block=first+head+one(section,'fps = DCAM_FPS_5000','fps = DCAM_FPS_2500')+sep+rest
        block=one(block,'send_fps=30;', 'send_fps=25;')
        assert block.count('DCAM_FPS_5000')==2
    block=one(block,'format = DUSS_PIXFMT_RAW16_OPAQUE\n buffer_nr = 3','format = DUSS_PIXFMT_RAW16_OPAQUE\n buffer_nr = '+str(buffers))
    (out/'view.conf').write_text(prefix+'[normal_liveview_raw_calib:basic]'+block)

def instrumentation(t):
    # Record clocks only; never copy source pixels or retain vendor objects.
    t=one(t,'struct src_slot {','#include "timing.h"\nstruct src_slot {\n    struct g50_clock *g50;')
    t=one(t,'priority_enter(&priority_evidence,&scope,tid);','S.slot[k].g50=g50_begin(r);\n    priority_enter(&priority_evidence,&scope,tid);')
    t=one(t,'if (pthread_mutex_trylock(&fused_mu))','struct g50_clock *g=S.slot[k].g50;\n    if (pthread_mutex_trylock(&fused_mu))')
    for text,n in [('void *handle = (void *)(uintptr_t)u64(frame, 0x20), *src = NULL;',0),
                   ('static uint32_t wb_clip;',1),('preprocess(src, enc.fr[fs].va, black, histogram_packet);',2),
                   ('oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4));',3),
                   ('/* All pool writes joined;',4),('if (rc) {\n        x2v_prepare_note(rc,3',5)]:
        a,t2=t.split('static int prepare_native(void *frame,int k,struct priority_record *priority_record)\n{')
        t=a+'static int prepare_native(void *frame,int k,struct priority_record *priority_record)\n{'+one(t2,text,'G50_T(g,'+str(n)+',now_ns());\n    '+text)
    t=one(t,'int fs = S.slot[k].encoder_slot;','struct g50_clock *g=S.slot[k].g50;\n        int fs = S.slot[k].encoder_slot;')
    t=one(t,'while ((rc = prr_enc_submit','G50_T(g,6,t);\n        while ((rc = prr_enc_submit')
    t=one(t,'note_ms(&S.sub_ms_max, t);','G50_T(g,7,now_ns());\n        note_ms(&S.sub_ms_max, t);')
    t=one(t,'x2v_fe_reset(&frame_evidence);','x2v_fe_reset(&frame_evidence);\n    memset(g50_clocks,0,sizeof g50_clocks);')
    t=one(t,'int trace_rc=x2v_fe_save','if (!e) g50_save(LIVE_DIR "/g50.bin",atomic_load(&frame_evidence.reserved));\n        int trace_rc=x2v_fe_save')
    return t

def resident(out):
    j=json.loads((BASE/'receipt.json').read_text())
    t=verified(BASE/'resident.c',j['candidate_source_sha256']).read_text()
    # The dispatcher keeps the entire 13b contract (incl. the still guard +
    # MF and VOT libraries). Only the private 30 slot runs this test image.
    # fps written to the operating control, capture, gyro and media is 50.
    for a,b in [('#define TOOLS_FPS 30','#define TOOLS_FPS 50\n#define X2V_REBUILD_ROW 1'),
       ('#include "../tools_raw_runtime.inc"','#include "g50_raw.inc"'),
       ('x2v_diag_raw(u32(frame,0xb4),u64(frame,0x30),30)','x2v_diag_raw(u32(frame,0xb4),u64(frame,0x30),50)'),
       ('"aprn", 30000, 1000','"aprn", 50000, 1000'),('x2v_motion_begin(d,30)','x2v_motion_begin(d,50)'),
       ('atomic_load(&S.clip),30,S.clip_begin_ns','atomic_load(&S.clip),50,S.clip_begin_ns'),
       (r'\"fourcc\":\"aprn\",\"width\":%d,\"height\":%d,\"fps\":30',r'\"fourcc\":\"aprn\",\"width\":%d,\"height\":%d,\"fps\":50'),
       ('#define X2V_DPC_MODE "MODE21_D30_V1"','#define X2V_DPC_MODE "MODE21_G50_V1"')]:
        t=one(t,a,b)
    a,b=t.split('static void end_clip(') if 'static void end_clip(' in t else t.split('    report_oem_dpc_first();\n    pthread_mutex_lock(&S.mu);')
    t=t[:len(t)-len(b)]+one(b,'written / 30.0','written / 50.0')
    inc=FUS/'resident-integration'
    for src,name in [(inc/'fused_runtime.inc','fused_runtime.inc'),(inc/'runtime/tools_raw_runtime.inc','g50_raw.inc')]:
        s=src.read_text().replace('TOOLS_FPS==30','X2V_REBUILD_ROW').replace('TOOLS_FPS == 30','X2V_REBUILD_ROW')
        (out/name).write_text(s)
    # Match 13b, not 12a's early 2ms slot deadline.
    slot=(EXP/'30fps-slot-wait-20261117m/slot_wait.h').read_text()
    (out/'slot_wait.h').write_text(one(slot,'deadline.tv_nsec+=2000000L;', 'deadline.tv_nsec+=16000000L;').replace('exceed 2ms','exceed 16ms'))
    shutil.copyfile(ROOT/'native-video/product/quality/preview_spots.h',out/'preview_spots.h')
    t=instrumentation(t)
    (out/'resident.c').write_text(t)

def build(tag,buffers,monitor):
    assert re.fullmatch('[a-z][a-z0-9]*',tag)
    out=OUT/tag
    out.mkdir(exist_ok=True,parents=True)
    assert not (out/'camera-started').exists()
    inputs(out,buffers,monitor)
    resident(out)
    import tune
    tune.install(out,tag,one,SNAP)
    if tag not in ('base','sync','aligned','lines','half','wc','input','balance'):
        for folder,name,cap in (('30fps-dynamic-rows-20261117q','priority_scope.h','PRIORITY_CAPACITY'),
                                ('30fps-frame-evidence-20261117n','frame_evidence.h','X2V_FE_CAPACITY')):
            trace=one((EXP/folder/name).read_text(),'#define '+cap+' 1024u','#define '+cap+' 4096u')
            if name=='frame_evidence.h':
                trace=one(trace,'sizeof(struct x2v_frame_evidence)<=65536','sizeof(struct x2v_frame_evidence)<=48*4096+64')
            elif tag.startswith('ticketicsdepnrtail'):
                trace=one(trace,'atomic_chunks_32','rows32_tail8_local_dpc')
                if 'fair' in tag:
                    # Only our three non-RT row helpers. Do not touch OEM threads,
                    # callback boost/lifetime or the waiting encoder consumer.
                    trace=one(trace,'int rc=X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)tid,-8);',
                              'int rc=X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)tid,-10);')
            (out/name).write_text(trace)
    j=json.loads((BASE/'receipt.json').read_text())
    for path,digest in j['main_reused_objects'].items(): verified(Path(path),digest)
    cmds=[]
    def run(c):
        cmds.append([str(x) for x in c])
        subprocess.run(cmds[-1],check=True,cwd=ROOT)
    ld=j['commands'][-1][:]
    so=out/'g50.so'
    ld[-1]=str(so)
    def rebuild(which,src,inc=()):
        obj,=[Path(o) for o in ld if Path(o).name==which]
        cc=j['commands'][0][:]; cc[cc.index('-c')+1]=str(out/src);cc[-1]=str(out/which)
        k=cc.index('-I')
        cc[k:k]=[x for p in (out,HERE,*inc) for x in ['-I',str(p)]]
        if 'a55' in tag and src=='resident.c':
            cc.insert(k,'-mtune=cortex_a55')
            cc[cc.index('-O2')]='-O3'
        run(cc)
        ld[ld.index(str(obj))]=str(out/which)
    rebuild('18-target_descriptor.c.o','target_descriptor.c')
    rebuild('fps_guard_session.o','fps_guard_session.c',[INIT])
    if tag!='base':rebuild('24-prr_enc.c.o','prr_enc.c')
    if tag not in ('base','sync'):
        dpc=EXP/'standby-usb-noise-20261209/oem/oem_spotmap.c'
        s=verified(dpc,j['oem_source_sha256']).read_text()
        needle='uint32_t x = sites[i] % X2V_DPC_W, y = sites[i] / X2V_DPC_W;'
        (out/'oem_spotmap.c').write_text(one(s,needle,'''if(i+9<count) {
            uint32_t k=sites[i+9], px=k%X2V_DPC_W, py=k/X2V_DPC_W;
            if(py>=2 && py<X2V_DPC_H-2) {
                const uint16_t *q=raster+stride*py+px;
                __builtin_prefetch(q);
                __builtin_prefetch(q+2*stride);
                __builtin_prefetch(q-2*stride);
            }
        }
        '''+needle))
        rebuild('oem_spotmap.o','oem_spotmap.c')
    rebuild('resident.o','resident.c')
    run(ld)
    a=elf_abi(Path(j['output']))
    b=elf_abi(so)
    assert a==b,(set(b[2])-set(a[2]),set(a[2])-set(b[2]))
    for symbol in [b'applied=50/1',b'MODE21_G50_V1',b'X2V_MODE21_G_50FPS',b'"fourcc":"aprn","width":%d,"height":%d,"fps":50']: assert symbol in so.read_bytes(),symbol
    meta={'tag':tag,'buffers':buffers,'monitor':monitor,'source':[3920,2946,7936],'output':[3888,2912,50],'driver':20,
          'sha256':sha(so),'conf':sha(out/'view.conf'),'abi_match':True,'commands':cmds}
    (out/'receipt.json').write_text(json.dumps(meta,indent=2))
    print(tag,meta['sha256'],so.stat().st_size)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('tag')
    p.add_argument('--buffers',type=int,choices=(3,4,5),default=5)
    p.add_argument('--monitor',type=int,choices=(25,50),default=50)
    args=p.parse_args()
    build(args.tag,args.buffers,args.monitor)
