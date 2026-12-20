"""Optional G50 observation delta; no camera operations or shared output."""
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
EXP=ROOT/'native-video/experimental'
L=ROOT/'local-verification'
BASE=L/'recovery-20261216/receivers/50-budget'
ENC=L/'next-20261215/g50/candidates/combined'
OUT=L/'recovery-20261216/audit-af/queue'


def one(s,anchor,repl):
    if s.count(anchor)!=1:
        raise ValueError(anchor)
    return s.replace(anchor,repl)


def encoder(s):
    s=one(s,'#define PRR_HAL_BUSY', '''__attribute__((visibility("hidden"))) void gq_acquired(void);
__attribute__((visibility("hidden"))) void gq_blocked(void);
#define PRR_HAL_BUSY''')
    s=one(s,'        if (!pending) {','        if (!pending) {\n            gq_blocked();')
    return one(s,'    int irc=duss_hal_mem_sync(f->ibuf,1);',
               '    gq_acquired();\n    int irc=duss_hal_mem_sync(f->ibuf,1);')


def receiver(s):
    s=one(s,'#include "submit.h"','#include "submit.h"\n#include "pressure_marks.h"')
    s=one(s,'        g50_submission=g;', '        g50_submission=g;\n        gq_select(pts);')
    s=one(s,'        g50_submission=NULL;', '        g50_submission=NULL;\n        gq_current=NULL;')
    s=one(s,'        uint32_t size = out.alen + out.blen;', '''        struct gq_harvest *qr=gq_get(out.pts,t);
        uint32_t size = out.alen + out.blen;''')
    s=one(s,'        while (ok && S.mov_open && (S.ring_in', '''        if(qr) {
            qr->size=size;
            qr->backlog_bytes=(uint32_t)(S.ring_in-S.ring_out);
            qr->wait_flags=(S.ring_in+size-S.ring_out>RING_BYTES?1u:0u) |
                           (S.fr_count==RING_FRAMES?2u:0u) | (S.writer_busy?4u:0u);
        }
        while (ok && S.mov_open && (S.ring_in''')
    s=one(s,'            ring_put(at, out.a, out.alen);','''            if(qr)qr->ring_wait_us=(uint32_t)((now_ns()-t)/1000u);
            ring_put(at, out.a, out.alen);''')
    s=one(s,'        prr_enc_release(&enc, &out);','''        uint64_t copied_at=qr?now_ns():0;
        if(qr && ok)qr->copy_us=(uint32_t)((copied_at-t)/1000u)-qr->ring_wait_us;
        prr_enc_release(&enc, &out);
        if(qr)qr->release_us=(uint32_t)((now_ns()-copied_at)/1000u);''')
    s=one(s,'        S.writer_busy = 1;', '''        const uint32_t gq_pending=(uint32_t)(S.ring_in-S.ring_out);
        S.writer_busy = 1;''')
    s=one(s,'        if (e) x2v_writer_note(err);','''        if (e) x2v_writer_note(err);
        gq_disk(t,now_ns(),(uint32_t)(to-from),gq_pending);''')
    s=one(s,'    memset(g50_clocks,0,sizeof g50_clocks);','''    memset(g50_clocks,0,sizeof g50_clocks);
    gq_begin();''')
    return one(s,'        int trace_rc=x2v_fe_save(','''        (void)gq_save(e || atomic_load(&S.lost) || written!=atomic_load(&S.copied),
            S.clip_begin_ns,atomic_load(&S.clip),written,(uint32_t)RING_BYTES);
        int trace_rc=x2v_fe_save(''')
