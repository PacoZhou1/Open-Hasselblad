/* Diagnostic only. No native pointers, waits, allocation or I/O in begin/end.
 * Reset before recording is enabled; export only after recording=0 + RAW drain.
 * Ordinals order reservations, not hardware delivery; overlap is observational.
 */
#ifndef X2V_FRAME_EVIDENCE_H
#define X2V_FRAME_EVIDENCE_H
#include <stdint.h>
#include <stdatomic.h>
#include <string.h>
#include <stdio.h>
#include <unistd.h>
#define X2V_FE_CAPACITY 1024u
#define X2V_FE_NO_PREP UINT32_MAX
#define X2V_FE_NO_RC INT32_MIN
enum { X2V_FE_SHAPE=1u, X2V_FE_OVERLAP=2u, X2V_FE_PREPARED=4u,
       X2V_FE_METADATA_UNAVAILABLE=8u };
enum { X2V_FE_INVALID_SHAPE=1u, X2V_FE_NO_SOURCE_SLOT=2u,
       X2V_FE_PREPARE_FAILED=3u, X2V_FE_QUEUED=4u };
#define X2V_FE_OUTCOME_SHIFT 8u
struct x2v_fe_record {
    uint64_t source_us, arrival_mono_ns, own_end_mono_ns;
    uint32_t callback_index, native_id, prepare_elapsed_us;
    int32_t prepare_rc;
    uint32_t flags;
    _Atomic uint32_t commit;
};
_Static_assert(sizeof(struct x2v_fe_record)==48, "trace record ABI");
struct x2v_frame_evidence {
    struct x2v_fe_record records[X2V_FE_CAPACITY];
    _Atomic uint64_t reserved, overflow;
};
_Static_assert(sizeof(struct x2v_frame_evidence)<=65536, "bounded trace storage");
static void x2v_fe_reset(struct x2v_frame_evidence *t)
{
    memset(t->records,0,sizeof t->records);
    atomic_store(&t->reserved,0);
    atomic_store(&t->overflow,0);
}
static struct x2v_fe_record *x2v_fe_begin(struct x2v_frame_evidence *t,
    uint32_t id, uint64_t source_us, uint64_t mono_ns, int shape, int overlap)
{
    uint64_t n=atomic_fetch_add_explicit(&t->reserved,1,memory_order_relaxed);
    if(n>=X2V_FE_CAPACITY) {
        atomic_fetch_add_explicit(&t->overflow,1,memory_order_relaxed);
        return NULL;
    }
    struct x2v_fe_record *r=&t->records[n];
    r->callback_index=(uint32_t)n;
    r->native_id=id;
    r->source_us=source_us;
    r->arrival_mono_ns=mono_ns;
    r->prepare_elapsed_us=X2V_FE_NO_PREP;
    r->prepare_rc=X2V_FE_NO_RC;
    r->flags=(shape?X2V_FE_SHAPE:X2V_FE_METADATA_UNAVAILABLE)|(overlap?X2V_FE_OVERLAP:0u);
    return r;
}
static void x2v_fe_prepare(struct x2v_fe_record *r,uint64_t start,uint64_t end,int rc)
{
    if(!r)return;
    r->flags|=X2V_FE_PREPARED;
    r->prepare_rc=rc;
    if(start && end>=start) {
        uint64_t us=(end-start)/1000u;
        r->prepare_elapsed_us=us<UINT32_MAX?(uint32_t)us:UINT32_MAX-1u;
    }
}
static void x2v_fe_outcome(struct x2v_fe_record *r,unsigned outcome)
{
    if(r)r->flags|=outcome<<X2V_FE_OUTCOME_SHIFT;
}
static void x2v_fe_end(struct x2v_fe_record *r,uint64_t end)
{
    if(!r)return;
    r->own_end_mono_ns=end;
    atomic_store_explicit(&r->commit,1,memory_order_release);
}
/* Caller owns stopped/drained clip. Failure is evidence loss, never clip error.
 * Fixed LIVE_DIR path is replaced after each take; copy before another take.
 */
static int x2v_fe_save(struct x2v_frame_evidence *t,const char *path,
    unsigned pid,unsigned clip,unsigned fps,uint64_t clip_begin_ns,
    uint64_t recording_enable_before_ns,uint64_t recording_disable_after_ns)
{
    char tmp[1024];
    int len=snprintf(tmp,sizeof tmp,"%s.tmp",path);
    if(len<0 || (size_t)len>=sizeof tmp)return -1;
    FILE *f=fopen(tmp,"w");
    if(!f)return -1;
    uint64_t n=atomic_load(&t->reserved), overflow=atomic_load(&t->overflow);
    unsigned count=n<X2V_FE_CAPACITY?(unsigned)n:X2V_FE_CAPACITY,committed=0;
    for(unsigned i=0;i<count;i++)committed+=atomic_load_explicit(&t->records[i].commit,memory_order_acquire)!=0;
    int failed=fprintf(f,"{\"schema\":1,\"pid\":%u,\"clip\":%u,\"fps\":%u,\"clip_begin_mono_ns\":%llu,\"recording_enable_before_ns\":%llu,\"recording_disable_after_ns\":%llu,\"capacity\":%u,\"record_bytes\":48,\"reserved\":%llu,\"used\":%u,\"committed\":%u,\"overflow\":%llu,\"coverage_partial\":%s}\n",
        pid,clip,fps,(unsigned long long)clip_begin_ns,
        (unsigned long long)recording_enable_before_ns,(unsigned long long)recording_disable_after_ns,X2V_FE_CAPACITY,
        (unsigned long long)n,count,committed,(unsigned long long)overflow,
        overflow || committed!=count ? "true":"false")<0;
    for(unsigned i=0;i<count;i++) {
        const struct x2v_fe_record *r=&t->records[i];
        unsigned commit=atomic_load_explicit(&r->commit,memory_order_acquire);
        if(!commit) { if(fprintf(f,"{\"callback_index\":%u,\"commit\":0}\n",i)<0)failed=1; continue; }
        if(fprintf(f,"{\"callback_index\":%u,\"native_id\":%u,\"source_us\":%llu,\"arrival_mono_ns\":%llu,\"own_end_mono_ns\":%llu,\"prepare_elapsed_us\":%u,\"prepare_rc\":%d,\"flags\":%u,\"commit\":1}\n",
            r->callback_index,r->native_id,(unsigned long long)r->source_us,
            (unsigned long long)r->arrival_mono_ns,(unsigned long long)r->own_end_mono_ns,
            r->prepare_elapsed_us,r->prepare_rc,r->flags)<0)failed=1;
    }
    if(fclose(f))failed=1;
    if(!failed && rename(tmp,path))failed=1;
    if(failed)unlink(tmp);
    return failed?-1:0;
}
#endif
