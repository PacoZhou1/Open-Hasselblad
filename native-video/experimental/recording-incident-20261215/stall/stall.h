/* Diagnostic build only. All time values are CLOCK_MONOTONIC ns.
 * W: issued pwrite interval plus backlog before and after that write, before retirement.
 * B: harvester waiting for space. F: raw admission failure, including after the
 * full detailed trace reaches its limit. No I/O, malloc, new locks or touching
 * the camera's frame data here. Read out after the movie has closed.
 */
#ifndef X2V_STALL_TRACE_H
#define X2V_STALL_TRACE_H
#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
#include <errno.h>
#define X2V_OBS_N 96u
#define X2V_OBS_WRITE_NS 40000000ull
struct stall_record {
    uint64_t from,until,q0,q1;
    uint32_t bytes,id;
    int err;
};
struct stall_stream {
    _Atomic unsigned count;
    struct stall_record event[X2V_OBS_N];
};
/* W/B under S.mu. F gets an index per failed callback; the command thread
 * already waits for all callbacks before saving. Separate event pools keep
 * long slow writes from suppressing the first real admission failure. */
struct stall_trace {struct stall_stream w,b,f;};
static struct stall_trace backlog;
static void stall_reset(void) {
    atomic_store(&backlog.w.count,0);
    atomic_store(&backlog.b.count,0);
    atomic_store(&backlog.f.count,0);
}
static inline void stall_note(struct stall_stream *stream,uint64_t from,uint64_t until,
                             uint64_t q0,uint64_t q1,uint32_t bytes,uint32_t id,int error) {
    unsigned i=atomic_fetch_add_explicit(&stream->count,1,memory_order_relaxed);
    if (i<X2V_OBS_N)
        stream->event[i]=(struct stall_record){from,until,q0,q1,bytes,id,error};
}
static void stall_write(uint64_t a,uint64_t b,uint64_t q0,uint64_t q1,uint32_t n,int err) {
    if (b<a || b-a>=X2V_OBS_WRITE_NS || err)
        stall_note(&backlog.w,a,b,q0,q1,n,0,err);
}
static int stall_stream_out(FILE *f, const char *kind,struct stall_stream *s) {
    unsigned total=atomic_load(&s->count);
    if (fprintf(f,"%s %u %u\n",kind,total,total<X2V_OBS_N?total:X2V_OBS_N)<0) return -1;
    for(unsigned i=0;i<total && i<X2V_OBS_N;i++) {
        const struct stall_record *r=&s->event[i];
        if(fprintf(f,"%llu %llu %llu %llu %u %u %d\n",
            (unsigned long long)r->from,(unsigned long long)r->until,
            (unsigned long long)r->q0,(unsigned long long)r->q1,r->bytes,r->id,r->err)<0) return -1;
    }
    return 0;
}
static int stall_save(const char *file,unsigned pid,unsigned clip,uint64_t begin,
                      uint64_t end,unsigned cap) {
    FILE *out=fopen(file,"w");
    if(!out)return -1;
    int fault=fprintf(out,"X2V_STALL1 %u %u %llu %llu %u\n",pid,clip,
        (unsigned long long)begin,(unsigned long long)end,cap)<0 ||
        stall_stream_out(out,"W",&backlog.w) || stall_stream_out(out,"B",&backlog.b) ||
        stall_stream_out(out,"F",&backlog.f) || fprintf(out,"%s\n","END")<0;
    if(fclose(out)) fault=1;
    return fault?-1:0;
}
_Static_assert(sizeof(struct stall_trace)<16u*1024,"trace size");
#endif
