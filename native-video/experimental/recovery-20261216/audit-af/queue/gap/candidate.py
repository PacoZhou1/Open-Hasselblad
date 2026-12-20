"""In-memory transformation of the B5-aligned receiver, never the original."""
from pathlib import Path
import sys

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent))
from probe import L,ROOT,EXP,ENC,one
BASE=L/'recovery-20261216/receivers/50-aligned'
OUT=L/'recovery-20261216/audit-af/queue/gap'


def change(s):
    s=one(s,'#include "submit.h"', '''#include "submit.h"
#define QG_TID() ((unsigned)syscall(SYS_gettid))
#include "witness.h"
static _Atomic unsigned qg_prr;''')
    s=one(s,'    recording_enable_before_ns=now_ns();',
          '    atomic_store(&qg_prr,atomic_load(&S.clip));\n    recording_enable_before_ns=now_ns();')
    s=one(s,'    recording_disable_after_ns=now_ns();',
          '    recording_disable_after_ns=now_ns();\n    atomic_store(&qg_prr,0);')
    s=one(s,'static void on_raw(void *frame)','static void on_raw(void *frame,struct qg_local *w)')
    s=one(s,'        if(S.mode==MODE_PRR) evidence=x2v_fe_begin(','''        if(ok && S.mode==MODE_PRR) {
            int saved=errno;
            atomic_fetch_add_explicit(&qg_live,1,memory_order_relaxed);
            *w=(struct qg_local){atomic_load(&S.clip),u32(frame,0xb4)};
            qg_arrived(*w,motion_stamp.mono_ns,S.clip_begin_ns,overlap);
            errno=saved;
        }
        if(S.mode==MODE_PRR) evidence=x2v_fe_begin(''')
    s=one(s,'''    if(evidence) {
        int saved_errno=errno;
        x2v_fe_end(evidence,now_ns());''','''    if(evidence || w->clip) {
        int saved_errno=errno;
        uint64_t end_ns=now_ns();
        if(w->clip) qg_left(end_ns);
        if(evidence) x2v_fe_end(evidence,end_ns);''')
    old="""    if (enabled && frame && name_is(port, X2V_PORT)) {
        if (name_is(name, X2V_NAME)) on_raw(frame);
        else if (name_is(name, "color_null")) on_colour(frame);
    }
    if (original) original(name, port, cfg, frame);"""
    new="""    struct qg_local w={0};
    unsigned kind=QG_RAW_ORIGINAL;
    uint64_t t=0,cpu=0;
    int before=errno;
    if (enabled && frame && name_is(port, X2V_PORT)) {
        if (name_is(name, X2V_NAME)) on_raw(frame,&w);
        else if (name_is(name, "color_null")) {
            unsigned prr=atomic_load(&qg_prr);
            if(prr && atomic_load(&S.recording)) {
                atomic_fetch_add_explicit(&qg_live,1,memory_order_relaxed);
                w.clip=prr;
                kind=QG_COLOUR_ORIGINAL;
                cpu=g50_cpu();
                t=now_ns();
                errno=before;
            }
            on_colour(frame);
            if(w.clip) qg_timed(QG_COLOUR_OWN,w,t,now_ns(),cpu,0);
        }
    }
    if(w.clip) {
        int saved=errno;
        cpu=g50_cpu();
        t=now_ns();
        errno=saved;
    }
    if (original) original(name, port, cfg, frame);
    if(w.clip) {
        int saved=errno;
        qg_timed(kind,w,t,now_ns(),cpu,0);
        atomic_fetch_sub_explicit(&qg_live,1,memory_order_relaxed);
        errno=saved;
    }"""
    s=one(s,old,new)
    s=one(s,'        if (e) x2v_writer_note(err);','''        if (e) x2v_writer_note(err);
        qg_timed(QG_DISK,(struct qg_local){atomic_load(&S.clip),0},t,now_ns(),0,(unsigned)(to-from));''')
    return one(s,'        int trace_rc=x2v_fe_save(','''        if (!e) (void)qg_save(LIVE_DIR "/g50-external.tmp",LIVE_DIR "/g50-external.txt",
            atomic_load(&S.clip),S.clip_begin_ns);
        int trace_rc=x2v_fe_save(''')
