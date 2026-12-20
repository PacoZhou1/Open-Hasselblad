"""Compile-only experiment: no device or publishing code."""
from pathlib import Path
import json,os,sys,subprocess,tempfile
HERE=Path(__file__).resolve().parent
S9=HERE.parent.parent/'transition-20261214'
sys.path.insert(0,str(S9))
from test_ring import parent,sha,B
from init_rates import ROOT,TRIAL,read,elf_abi,one
from timed import FE
def hook(s):
    s=one(s,'#include "frame_evidence.h"','#include "frame_evidence.h"\n#include "stall.h"')
    s=one(s,'    S.ring_in = m.pos;','    stall_reset();\n    S.ring_in = m.pos;')
    for flag,field in [('ok?X2V_FE_NO_SOURCE_SLOT:X2V_FE_INVALID_SHAPE','ok?-1:-2'),('X2V_FE_PREPARE_FAILED','copy_rc')]:
        old='            x2v_fe_outcome(evidence,'+flag+');'
        s=one(s,old,old+'''
            if(S.mode==MODE_PRR) {
                int old_errno=errno;
                stall_note(&backlog.f,motion_stamp.mono_ns,now_ns(),0,0,0,ok?u32(frame,0xb4):0,'''+field+''');
                errno=old_errno;
            }''')
    s=one(s,'''        while (ok && S.mov_open && (S.ring_in + size - S.ring_out > RING_BYTES || S.fr_count == RING_FRAMES))
            pthread_cond_wait(&S.cv, &S.mu);''','''        uint64_t stall_from=0, stalled_bytes=0;
        while (ok && S.mov_open && (S.ring_in + size - S.ring_out > RING_BYTES || S.fr_count == RING_FRAMES)) {
            if (!stall_from) {
                stalled_bytes=S.ring_in-S.ring_out;
                stall_from=now_ns();
            }
            pthread_cond_wait(&S.cv, &S.mu);
        }
        if (stall_from && S.mov_open)
            stall_note(&backlog.b,stall_from,now_ns(),stalled_bytes,S.ring_in-S.ring_out,size,0,0);''')
    s=one(s,'        S.writer_busy = 1;','''        S.writer_busy = 1;
        uint64_t queued=S.ring_in-S.ring_out;''')
    s=one(s,'        if (e) x2v_writer_note(err);','''        uint64_t returned=now_ns();
        if (e) x2v_writer_note(err);''')
    s=one(s,'        if (direct < 0) S.direct = 0;', '''        if (direct < 0) S.direct = 0;
        stall_write(t,returned,queued,S.ring_in-S.ring_out,(uint32_t)(to-from),err);''')
    s=one(s,'        int trace_rc=x2v_fe_save(','''        if(!e && stall_save(LIVE_DIR "/writer-stalls.txt",(unsigned)getpid(),
                          atomic_load(&S.clip),recording_enable_before_ns,recording_disable_after_ns,
                          (unsigned)RING_BYTES))
            fprintf(stderr,"X2V_STALL trace_save_failed\\n");
        int trace_rc=x2v_fe_save(''')
    return s

def compile_one(tmp,fps,transform=hook,include=HERE,allow=()):
    pkg=read(ROOT/'releases/x2v-20261215s-controls/manifest.json')
    d=parent(fps)
    base=B/'integrated'/str(fps)
    old=d/f'quality{fps}.so'
    assert pkg['runtime'][f'/system/lib64/libx2v_quality{fps}_20261215q.so']==sha(old)
    src=tmp/'resident.c'
    out=tmp/old.name
    src.write_text(transform((d/'resident.c').read_text()))
    rec=read(base/'receipt.json')
    assert all(sha(base/h)==sig for h,sig in rec['headers'].items())
    cc,link=rec['commands']
    for cmd in (cc,link):
        assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert Path(cc[-3])==base/'resident.c' and Path(cc[-1])==base/'resident.o'
    if fps!=30:
        idx=next(i for i,c in enumerate(link) if c.endswith('16-fps_guard_session.c.o'))
        link[idx]=str(TRIAL/str(fps)/'guard.o')
    link[link.index(cc[-1])]=str(tmp/'resident.o')
    cc[-3]=str(src);cc[-1]=str(tmp/'resident.o');link[-1]=str(out)
    idx=cc.index('-I')
    cc[idx:idx]=['-I',str(include),'-I',str(d),'-I',str(base),'-I',str(FE)]
    for cmd in (cc,link):
        subprocess.run(cmd,cwd=ROOT,check=True)
    before=elf_abi(old);after=elf_abi(out)
    assert before[:2]==after[:2]
    added=sorted(set(after[2])-set(before[2]))
    assert not set(added)-set(allow),added
    return dict(parent=sha(old),source=sha(src),product=sha(out),imports=added)
def run():
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    with tempfile.TemporaryDirectory() as td:
        result={fps:compile_one(Path(td),fps) for fps in (30,24,25)}
    (HERE/'compiled.json').write_text(json.dumps(dict(stage='host-side cross-compile only; no live deployment',
         tracer=sha(HERE/'stall.h'),variants=result),indent=2)+'\n')
    print('24/25/30 OK: same ABI and no additional imported symbols, capture only')
if __name__=='__main__':run()
