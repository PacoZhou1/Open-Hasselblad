"""24/25p: carry over only the bounded recording callback from 30p.
Keep C-mode sensor, color, NR, histogram, DPC, slot count and clock intact."""
from pathlib import Path
from init_rates import ROOT,B,TRIAL,HERE,read,one,elf_abi,sha
import os,sys,json,re,subprocess,shutil
WORK=B/'transition/timed'
FE=HERE.parent/'30fps-frame-evidence-20261117n'
def span(s,a,b):
    pos=s.index(a)
    return s[pos:s.index(b,pos+len(a))]
def adapt(code,from30,rate):
    assert rate in (24,25) and '#define BASE_SLOTS 2' in code
    before=code
    code=one(code,'#define RESIDENT_TOKEN', '''#include "priority_scope.h"
#include "frame_evidence.h"
static struct priority_evidence priority_evidence;
static struct x2v_frame_evidence frame_evidence;
static uint64_t recording_enable_before_ns,recording_disable_after_ns;
#define RESIDENT_TOKEN''')
    region=lambda s:span(s,'static int prepare_native(void *frame','    atomic_fetch_sub(&S.in_flight')
    old=region(code)
    new=region(from30).replace('u64(frame,0x30),30);','u64(frame,0x30),'+str(rate)+');')
    new=one(new,'int z = S.mode == MODE_PRR && i == BASE_SLOTS && !S.slot[i].data ? SLOT_ABSENT : 0;', 'int z = 0;')
    new=one(new,'S.slot[k].data ? 0 : SLOT_ABSENT','0')
    code=one(code,old,new)
    code=one(code,'    struct x2v_row_schedule schedule;', '''    struct x2v_row_schedule schedule;
    uint64_t dispatch_ns,part_start_ns[POOL_PARTS],part_end_ns[POOL_PARTS],owner_wait_ns;
    uint32_t part_rows[POOL_PARTS],part_chunks[POOL_PARTS];''')
    block=span(code,'static void part_rows(int part)','static void *pool_worker')
    timed=block.replace('    (void)part;','    P.part_start_ns[part]=now_ns();\n    unsigned rows=0,chunks=0;')
    timed=one(timed,'    }\n}\n','''        rows+=last-first; chunks++;
    }
    P.part_rows[part]=rows; P.part_chunks[part]=chunks;
    P.part_end_ns[part]=now_ns();
}
''')
    code=one(code,block,timed)
    code=one(code,'    recorder_priority();\n    int part = (int)(intptr_t)arg;',
             '''    int part = (int)(intptr_t)arg;
    if(priority_evidence.boost_enabled)
        priority_pool_setup(&priority_evidence,(unsigned)part,(int)syscall(SYS_gettid));
    else recorder_priority();''')
    code=one(code,'    x2v_rows_reset(&P.schedule);','    x2v_rows_reset(&P.schedule);\n    P.dispatch_ns=now_ns();')
    code=one(code,'    part_rows(0);\n    pthread_mutex_lock(&P.mu);',
        '    part_rows(0);\n    uint64_t wait_start=now_ns();\n    pthread_mutex_lock(&P.mu);')
    code=one(code,'    while (P.pending) pthread_cond_wait(&P.done, &P.mu);',
        '    while (P.pending) pthread_cond_wait(&P.done, &P.mu);\n    P.owner_wait_ns=now_ns()-wait_start;')
    code=one(code,'static int prepare_native(void *frame, int k)\n',
        'static int prepare_native(void *frame,int k,struct priority_record *priority_record)\n')
    t='        oem_dpc_encode(enc.fr[fs].va,u32(frame,0xb4));'
    code=one(code,t,t+'\n        priority_capture_times(priority_record,P.dispatch_ns,P.part_start_ns,P.part_end_ns,P.owner_wait_ns,P.part_rows,P.part_chunks);')
    code=one(code,'    tools_trace_reset();','    tools_trace_reset();\n    x2v_fe_reset(&frame_evidence);\n    priority_reset(&priority_evidence);')
    i=code.index('    tools_trace_reset();')
    code=code[:i]+one(code[i:],'    atomic_store(&S.recording, 1);','    recording_enable_before_ns=now_ns();\n    atomic_store(&S.recording, 1);')
    t='    atomic_store(&S.recording, 0);\n    while (atomic_load(&S.in_flight)) usleep(1000);\n    report_oem_dpc_first();'
    code=one(code,t,t.replace('\n','\n    recording_disable_after_ns=now_ns();\n',1))
    t='    finish_clip(j, n, written, atomic_load(&S.dropped), secs, e);\n    fprintf(stderr, "X2V_RESIDENT clip_end frames='
    save=span(from30,'    { /* recording=0 and in_flight drained above',t)
    code=one(code,t,one(save,'S.clip),30,S.clip_begin_ns','S.clip),'+str(rate)+',S.clip_begin_ns')+t)
    t='    if (!t || strcmp(t, RESIDENT_TOKEN)) return;'
    code=one(code,t,t+'''
    const char *boost=getenv("X2V_PRR_PRIORITY_BOOST");
    priority_evidence.boost_enabled=boost && !strcmp(boost,"1");''')
    for k in ['#define TOOLS_FPS '+str(rate),'MODE21_C'+str(rate)+'_V1','"aprn", '+str(rate)+'000, 1000',
              '#define BASE_SLOTS 2','x2v_frame_nr,0);','x2v_motion_begin(d,'+str(rate)+')']:
        assert k in code and before.count(k)==code.count(k),k
    return code

def sliced(code):
    decl=('static struct x2v_dpc_patch dpc_patch[X2V_DPC_MAX_SITES];\n'
          'static size_t dpc_count;\nstatic _Atomic int dpc_clip;')
    code=one(code,decl,'')
    key='static void part_rows(int part)'
    code=one(code,key,decl+'''
#include "slice.h"
static struct x2v_slice row_map;
static int plan_enabled;
'''+key)
    code=one(code,'    atomic_store_explicit(&preview_count,dpc_count,memory_order_release);',
          '''    if(dpc_count && x2v_slice_index(&row_map,dpc_sites,dpc_count))
        fprintf(stderr,"X2V_DPC no slice; whole-map fallback\\n");
    atomic_store_explicit(&preview_count,dpc_count,memory_order_release);''')
    code=one(code,'    x2v_rows_reset(&P.schedule);','''    x2v_rows_reset(&P.schedule);
    plan_enabled=atomic_load(&dpc_clip) && row_map.count==dpc_count && dpc_count &&
        pre.g.width==X2V_DPC_W && pre.g.height==X2V_DPC_H && pre.g.dst_stride_px>=X2V_DPC_W;
    if(plan_enabled)x2v_slice_reset(&row_map);''')
    code=one(code,'        rows+=last-first; chunks++;','''        if(plan_enabled)
            x2v_slice_interior(&row_map,P.dst,pre.g.dst_stride_px,dpc_sites,dpc_patch,first,last);
        rows+=last-first; chunks++;''')
    code=one(code,'    int rc=x2v_dpc_repair(raster,stride,stride*pre.g.height,dpc_sites,dpc_count,dpc_patch,&changed);',
             '''    int rc=plan_enabled ?
        x2v_slice_finish(&row_map,raster,stride,dpc_sites,dpc_count,dpc_patch,&changed) :
        x2v_dpc_repair(raster,stride,stride*pre.g.height,dpc_sites,dpc_count,dpc_patch,&changed);''')
    return code

def build(fps,slice_plan=False):
    d=B/'integrated'/str(fps);tr=B/'integrated/30'
    i=read(d/'receipt.json');j=read(tr/'receipt.json')
    assert sha(d/'resident.c')==i['source'] and sha(tr/'resident.c')==j['source']
    assert sha(tr/'priority_scope.h')==j['headers']['priority_scope.h']
    assert all(sha(d/h)==v for h,v in i['headers'].items())
    dest=(WORK.parent/'sliced' if slice_plan else WORK)/str(fps)
    assert not (dest/'staged').exists()
    dest.mkdir(exist_ok=True,parents=True)
    shutil.copyfile(tr/'priority_scope.h',dest/'priority_scope.h')
    source=adapt((d/'resident.c').read_text(),(tr/'resident.c').read_text(),fps)
    if slice_plan:
        source=sliced(source)
        shutil.copyfile(HERE/'slice.h',dest/'slice.h')
    (dest/'resident.c').write_text(source)
    for k in ('ZIG_LOCAL_CACHE_DIR','ZIG_GLOBAL_CACHE_DIR'):
        os.environ[k]=str(ROOT/'local-verification/dr-curve-20261214'/k.lower())
    cc,link=i['commands']
    for cmd in (cc,link):assert cmd[:4]==[str(ROOT/'.venv/bin/python'),'-m','ziglang','cc']
    assert Path(cc[-3])==d/'resident.c' and Path(cc[-1])==d/'resident.o'
    guard=TRIAL/str(fps);obj=f'quality{fps}.so'
    assert read(guard/'receipt.json')['sha256']==sha(guard/obj)
    at=next(k for k,x in enumerate(link) if x.endswith('16-fps_guard_session.c.o'))
    link[at]=str(guard/'guard.o')
    link[link.index(cc[-1])]=str(dest/'resident.o')
    cc[-3]=str(dest/'resident.c')
    cc[-1]=str(dest/'resident.o')
    link[-1]=str(dest/obj)
    cc[cc.index('-I'):cc.index('-I')]=['-I',str(FE)]
    subprocess.run(cc,cwd=ROOT,check=True)
    subprocess.run(link,cwd=ROOT,check=True)
    old=elf_abi(guard/obj);new=elf_abi(dest/obj)
    assert old[:2]==new[:2] and not set(new[2])-set(old[2])-set(elf_abi(tr/'quality30.so')[2])
    proof=dict(fps=fps,sha=sha(dest/obj),parent=sha(guard/obj),resident=sha(dest/'resident.c'),
               source_clock=sha(FE/'frame_evidence.h'),import_change=sorted(set(new[2])-set(old[2])))
    print(proof)
    (dest/'receipt.json').write_text(json.dumps(proof,indent=2)+'\n')
if __name__=='__main__':build(int(sys.argv[1]),sys.argv[2:]==['sliced'])
