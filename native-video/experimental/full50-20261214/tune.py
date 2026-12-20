"""G50 post-prepare telemetry. Frame clocks belong to callback then submit,
never to hardware callbacks, and are serialized after the queue drains."""
def install(out,tag,one,snap):
    if tag=='base':return
    enc=(snap/'prores-raw-encoder/prr_enc.c').read_text()
    enc=one(enc,'#define PRR_HAL_BUSY', '''#include <stdatomic.h>
extern void g50_submit_begin(uint64_t pts);
extern void g50_sync_end(int rc);
extern void g50_hal_end(int rc);
extern void g50_packet(int dir,int rc,unsigned length);
#define PRR_HAL_BUSY''')
    enc=one(enc,'(void)duss_hal_mem_sync(f->fbuf, 2);','''g50_submit_begin(pts);
    int sync_rc=duss_hal_mem_sync(f->fbuf, 2);
    g50_sync_end(sync_rc);''')
    enc=one(enc,'int rc = duss_hal_msenc_encfrm(e->enc, k);','int rc = duss_hal_msenc_encfrm(e->enc, k);\n    g50_hal_end(rc);')
    for i in (1,2):
        a=f'duss_hal_mem_sync_ext(p->buf[k], {i}, 0, p->span[k])'
        enc=one(enc,'(void)'+a+';',f'g50_packet({i},{a},p->span[k]);')
    if tag!='sync':
        # The consumer owns the whole pair until release. Round only the
        # maintenance range (not the returned sample length) inside its buffer.
        enc=one(enc,'for (int k = 0; k < 2; k++)\n                    if (p->span[k])',
                '''for (int k=0;k<2;k++) {
                    uint64_t len=((uint64_t)p->span[k]+4095)&~4095ull;
                    p->span[k]=(uint32_t)(len<e->stream_bytes?len:e->stream_bytes);
                }
                for (int k = 0; k < 2; k++)
                    if (p->span[k])''')
    write_only=tag not in ('base','sync','aligned','lines','half')
    if write_only:
        enc=one(enc,'e->frame_bytes, PRR_MEM_CACHED','e->frame_bytes, 0')
    if tag.startswith('ticketics'):
        # The stock RC consumes the small ICS plane with scalar loads.
        # Use cached CPU input for this plane and publish initialized zeros
        # once. The encoded Bayer plane still has the write-only policy.
        enc=one(enc,'e->ics_bytes, 0)))','e->ics_bytes, PRR_MEM_CACHED)))')
        enc=one(enc,'memset(iva, 0, e->ics_bytes);','''memset(iva, 0, e->ics_bytes);
        if ((rc=duss_hal_mem_sync(f->ibuf,2))) return rc;''')
        enc=one(enc,'struct prr_frame_slot *f = &e->fr[slot];','''struct prr_frame_slot *f = &e->fr[slot];
    int irc=duss_hal_mem_sync(f->ibuf,1);
    if (irc) {
        pthread_mutex_lock(&e->mu);
        f->busy=0;
        pthread_cond_broadcast(&e->cv);
        pthread_mutex_unlock(&e->mu);
        return -EIO;
    }''')
    (out/'prr_enc.c').write_text(enc)
    resident=(out/'resident.c').read_text()
    resident=one(resident,'struct src_slot {','#include "submit.h"\nstruct src_slot {')
    resident=one(resident,'G50_T(g,6,t);','g50_submission=g;\n        G50_T(g,6,t);')
    resident=one(resident,'G50_T(g,7,now_ns());','G50_T(g,7,now_ns());\n        g50_submission=NULL;')
    resident=one(resident,'if (!e) g50_save','if (!e) g50_summary();\n        if (!e) g50_save')
    if tag!='sync':
        resident=one(resident,'#include "timing.h"','#include "timing.h"\n#include "optical.h"')
        resident=one(resident,'float black=x2v_fused_black(&fused_pre_ops,&pre,src,histogram_packet);','''float black = (!histogram_packet || (x2v_hist_validate_pre(histogram_packet,&pre)&&!histogram_packet->nob))
            ? g50_black(&pre,src,histogram_packet)
            : x2v_fused_black(&fused_pre_ops,&pre,src,histogram_packet);''')
    if write_only and tag!='wc':
        resident=one(resident,'static void oem_dpc_encode(uint16_t *raster, uint32_t frame)',
            '#include "input_dpc.h"\nstatic void oem_dpc_encode(uint16_t *raster, uint32_t frame,const uint16_t *src,float black)')
        resident=one(resident,'x2v_dpc_repair(raster,stride,stride*pre.g.height,dpc_sites,',
                         'g50_dpc(&pre,src,black,raster,stride,dpc_sites,')
        resident=one(resident,'oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4));',
                       'oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4),src,black);')
    if tag.startswith('ticketicsdep'):
        resident=one(resident,'#include "input_dpc.h"','#include "dependents.h"\nstatic size_t dep_rebuilt;')
        fix='int rc=g50_dpc(&pre,src,black,raster,stride,dpc_sites,dpc_count,dpc_patch,&changed);'
        resident=one(resident,fix,fix+'\n    if (!rc && changed) dep_rebuilt+=g50_dependents(&pre,src,black,raster,stride,dpc_sites,dpc_count,dpc_patch);')
        resident=one(resident,'if (!e) g50_summary();','if (!e) { g50_summary(); fprintf(stderr,"G50 dependent_sites=%zu\\n",dep_rebuilt); dep_rebuilt=0; }')
    if tag.startswith('ticketicsdepnr'):
        from pathlib import Path
        import shutil
        ex=Path(__file__).resolve().parent.parent
        nr=ex/'quality-20261214'
        import importlib.util
        mod=importlib.util.spec_from_file_location('tuning_extract',nr/'profile.py')
        tune=importlib.util.module_from_spec(mod)
        mod.loader.exec_module(tune)
        tune.emit(out)
        for f in (nr/'noise.h',nr/'fused_nr.h',ex/'high-iso-20261213/dependent_rows.h'):
            shutil.copy2(f,out/f.name)
        shutil.copy2(nr/'rows.h',out/'nr_rows.h')
        resident=one(resident,'#include "optical.h"','')
        marker='/* ---------- preprocess pool ---------- */'
        resident=one(resident,marker,'#define X2V_FUSED_50_NR 1\n#include "fused_nr.h"\n'+marker)
        resident=one(resident,'static void arm_oem_dpc_clip(void)\n{','static void arm_oem_dpc_clip(void)\n{\n    nr_reset();')
        resident=one(resident,'P.src = src; P.dst = dst;', 'nr_pick(black);\n    P.src = src; P.dst = dst;')
        resident=one(resident,'G50_T(g,2,now_ns());','nr_clock(u32(frame,0xb4),u64(frame,0x30));\n        G50_T(g,2,now_ns());')
        call='x2v_fused_rows(&fused_pre_ops,&pre,P.src,P.dst,P.black,(int)first,(int)last,P.histogram_packet);'
        resident=one(resident,call,'if(x2v_frame_nr.iso)x2v_nr_rows(&pre,P.src,P.dst,P.black,(int)first,(int)last,P.histogram_packet,x2v_frame_nr,1);\n        else '+call)
        resident=one(resident,'if (!rc && changed) dep_rebuilt+=','if (!rc && changed) nr_fixes+=(unsigned)changed;\n    if (!rc && changed) dep_rebuilt+=')
        resident=one(resident,'g50_summary(); fprintf','nr_deps=(unsigned)dep_rebuilt; nr_report(); g50_summary(); fprintf')
    if tag=='lines':
        resident=one(resident,'#include "optical.h"','#include "optical.h"\n#include "rows.h"')
        resident=one(resident,'x2v_fused_rows(&fused_pre_ops,&pre,P.src,P.dst,P.black,(int)first,(int)last,P.histogram_packet);',
                 '''if(!P.histogram_packet)g50_rows(&pre,P.src,P.dst,P.black,(int)first,(int)last);
        else x2v_fused_rows(&fused_pre_ops,&pre,P.src,P.dst,P.black,(int)first,(int)last,P.histogram_packet);''')
    desc=tag.startswith('ticket')
    if tag in ('balance','balance4') or desc:
        # Leave RT capture, UI, control and kernel policies untouched. Submit
        # is the sole blocking consumer on the encoder's critical path.
        resident=one(resident,'pthread_setname_np(pthread_self(), "x2v-enc");\n    recorder_priority();',
            'pthread_setname_np(pthread_self(), "x2v-enc");\n    setpriority(PRIO_PROCESS,(id_t)syscall(SYS_gettid),-11);')
    if tag=='balance4' or desc:
        resident=one(resident,'0, 0, 3, 3, 0, 1, 10u << 20','0, 0, 4, 3, 0, 1, 10u << 20')
    if desc:
        # The PRR queue only owns encoder slot IDs. Its next ticket must
        # be available even when every real encoder input is in flight.
        # Do not allocate a fourth DNG payload or expose a null data slot
        # to any copy-based codec. Return the ticket to its original state.
        resident=one(resident,'int z = 0;\n            if (atomic_compare_exchange_strong(&S.slot[i].state',
            'int z = S.mode==MODE_PRR && !S.slot[i].data ? SLOT_ABSENT : 0;\n            if (atomic_compare_exchange_strong(&S.slot[i].state')
        release='atomic_store(&S.slot[k].state, 0);'
        assert resident.count(release)==3
        resident=resident.replace(release,'atomic_store(&S.slot[k].state,S.slot[k].data?0:SLOT_ABSENT);')
    if tag.startswith('ticketicsdepnrtail'):
        import row_plan
        resident=row_plan.patch(resident,one)
        if 'exact' in tag:
            import exact_mix
            exact_mix.install(out,one)
            if tag.endswith('exactrow'):
                exact_mix.contiguous(out,one)
        if tag.endswith('off'):
            # Only for the matched G50 reference. Preserve AE polling, telemetry,
            # local DPC, class repair and all buffer/scheduler choices.
            header=out/'fused_nr.h'
            header.write_text(one(header.read_text(),'    nr_seen++;',
                '    x2v_frame_nr.iso=0; /* G50 matched NR-off reference */\n    nr_seen++;'))
    (out/'resident.c').write_text(resident)
