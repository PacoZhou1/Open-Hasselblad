from pathlib import Path
import hashlib,difflib,json
H=Path(__file__).resolve().parent;P=H.parent;R=P.parents[4];BASE=R/'native-video/experimental/full-review-fixes-20261117/capture'
def once(s,a,b):assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
patches=[];sources={}
for fps in [24,25,30]:
 source=BASE/str(fps)/'resident.c';s=source.read_text();s=once(s,'#include "writer_failure.h"','#include "writer_failure.h"\n#include "fused_hist.h"')
 s=once(s,'static void tools_stats_maybe(const void *, uint64_t);','static void tools_stats_maybe(const void *, uint64_t);\nstatic void fused_hist_consume(void);\nstatic int fused_hist_recording_active(void);\nstatic struct x2v_hist_meta tools_fused_meta;\nstatic void fused_hist_write_fields(FILE *,const struct x2v_hist_meta *);')
 s=once(s,'#include "../tools_worker.inc"','#include "../tools_worker.inc"\n#include "fused_runtime.inc"')
 s=once(s,'    float black;\n} P =','    float black;\n    struct x2v_hist_packet *histogram_packet;\n} P =')
 s=once(s,'    prr_pre_rows(&pre, P.src, P.dst, P.black, h * part / POOL_PARTS, h * (part + 1) / POOL_PARTS);','    x2v_fused_rows(&fused_pre_ops, &pre, P.src, P.dst, P.black, h * part / POOL_PARTS, h * (part + 1) / POOL_PARTS, P.histogram_packet);')
 s=once(s,'static void preprocess(const uint16_t *src, uint16_t *dst, float black)','static void preprocess(const uint16_t *src, uint16_t *dst, float black, struct x2v_hist_packet *histogram_packet)')
 s=once(s,'    P.src = src; P.dst = dst; P.black = black;','    P.src = src; P.dst = dst; P.black = black; P.histogram_packet = histogram_packet;')
 s=once(s,'        tools_stats_maybe(src, u64(frame, 0x30));\n        float black = prr_pre_black(&pre, src);','''        struct x2v_hist_packet *histogram_packet = NULL;
        if (atomic_load(&fused_hist_active)) histogram_packet=fused_hist_begin(frame,t);
        else tools_stats_maybe(src,u64(frame,0x30));
        float black=x2v_fused_black(&fused_pre_ops,&pre,src,histogram_packet);
        /* Validate once on callback owner before the four pool workers. */
        if(histogram_packet&&!x2v_hist_validate_pre(histogram_packet,&pre)){
            x2v_hist_producer_abort(&fused_hist_engine,histogram_packet);histogram_packet=NULL;
        }''')
 s=once(s,'        preprocess(src, enc.fr[fs].va, black);','''        preprocess(src, enc.fr[fs].va, black, histogram_packet);
        if(histogram_packet) (void)x2v_hist_producer_finish(&fused_hist_engine,histogram_packet);''')
 # Enter only after the CPU preprocessor is ready; source/PID scope checked on
 # the control thread, never by per-frame file IO or native SDK queries.
 s=once(s,'                    int pe = 0; /* AF idle trial: encoder opens on actual record. */','                    int hr=fused_hist_activate();\n                    fprintf(stderr,"X2V_HIST activate rc=%d\\n",hr);\n                    int pe = 0; /* AF idle trial: encoder opens on actual record. */')
 s=once(s,'                    int mode = !strcmp(arg2, "h264") ? MODE_H264 : !strcmp(arg2, "dng") ? MODE_DNG : MODE_PRR;','                    if(!atomic_load(&fused_hist_active)) (void)fused_hist_activate();\n                    int mode = !strcmp(arg2, "h264") ? MODE_H264 : !strcmp(arg2, "dng") ? MODE_DNG : MODE_PRR;')
 # Existing exposure worker is the sole external consumer. Revoke before its
 # existing join; don't treat stop=0 alone as proof the external worker joined.
 s=s.replace('                    reference_exposure_stop();','                    fused_hist_revoke();\n                    reference_exposure_stop();')
 s=once(s,'                    fprintf(stderr, "X2V_RESIDENT release guard_absorbed=%u\\n", x2v_session_guard_absorbed());','''                    int he=fused_hist_stopped();
                    if(he){S.error=he;atomic_store(&S.state,ST_ERROR);ack=seq;write_status(ack);continue;}
                    fprintf(stderr, "X2V_RESIDENT release guard_absorbed=%u\\n", x2v_session_guard_absorbed());''')
 s=once(s,'                    vrec_disarm();\n                    ack = seq;','''                    vrec_disarm();
                    int he=fused_hist_stopped();
                    if(he){S.error=he;atomic_store(&S.state,ST_ERROR);ack=seq;write_status(ack);return NULL;}
                    ack = seq;''')
 s=once(s,'    int e = hook_bind();','''    /* CPU-only packet initialization precedes enabled/callbacks/consumer.
     * Activation and any stats processing still wait for an owned RAW source. */
    if(!x2v_hist_engine_init(&fused_hist_engine,(unsigned)getpid())) atomic_store(&fused_hist_initialized,1);
    int e = hook_bind();''')
 out=H/str(fps)/'resident.c';out.parent.mkdir(exist_ok=True);out.write_text(s);sources[str(fps)]=dict(path=str(source),sha256=hashlib.sha256(source.read_bytes()).hexdigest());patches.append(''.join(difflib.unified_diff(source.read_text().splitlines(True),s.splitlines(True),fromfile=f'17g/{fps}/resident.c',tofile=f'hist-fused/{fps}/resident.c')))
# Override the exact relative include through a deliberate early anchor -I.
runtime=R/'native-video/experimental/x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/x2v-bugfix-20261110/tools_raw_runtime.inc';s=runtime.read_text();s=once(s,'static void tools_stats_maybe(const void *raw, uint64_t source_ts)\n{','''static void tools_stats_maybe(const void *raw, uint64_t source_ts)
{
    /* RAW-view PRR preview map_copy must not duplicate queued fused sampling. */
    if(fused_hist_recording_active())return;''');s=once(s,'    if (!atomic_load(&tools_stats_enabled)) return;','    fused_hist_consume();\n    if (!atomic_load(&tools_stats_enabled)) return;');s=once(s,'    if (pthread_mutex_trylock(&tools_stats_mu)) return;','''    if (pthread_mutex_trylock(&tools_stats_mu)) return;
    uint64_t current_at=atomic_load(&tools_stats_at);
    /* Recheck after preemption before trylock: an asynchronous newer sample
     * or a PRR mode switch may have won since the original early gate. */
    if(fused_hist_recording_active() || !source_ts || (tools_stats_ts && source_ts<=tools_stats_ts) || now<current_at || now-current_at<200000000ull){
        pthread_mutex_unlock(&tools_stats_mu);return;
    }''')
s=once(s,'    tools_stats_ts = source_ts;','    tools_stats_ts = source_ts;\n    memset(&tools_fused_meta,0,sizeof tools_fused_meta);')
s=once(s,'    uint64_t at, ts, epoch;','    uint64_t at, ts, epoch;\n    struct x2v_hist_meta fused_meta;')
s=once(s,'    data = tools_stats; ts = tools_stats_ts; epoch = tools_stats_epoch;','    data = tools_stats; ts = tools_stats_ts; epoch = tools_stats_epoch; fused_meta=tools_fused_meta;')
s=once(s,'    fputs("]}\\n", f);','    fputs("]",f); fused_hist_write_fields(f,&fused_meta); fputs("}\\n",f);')
(H/'runtime/tools_raw_runtime.inc').write_text(s)
(H/'resident-integration.patch').write_text(''.join(patches)+''.join(difflib.unified_diff(runtime.read_text().splitlines(True),s.splitlines(True),fromfile='17g/tools_raw_runtime.inc',tofile='hist-fused/tools_raw_runtime.inc')))
(H/'source-baseline.json').write_text(json.dumps(sources,indent=2)+'\n');print('prepared 3 resident candidates; original files untouched')
