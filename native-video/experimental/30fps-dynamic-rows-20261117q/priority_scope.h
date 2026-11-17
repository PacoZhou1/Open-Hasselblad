#ifndef X2V_PRIORITY_SCOPE_H
#define X2V_PRIORITY_SCOPE_H
#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
#include <string.h>
#include <errno.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <unistd.h>
#ifndef X2V_PRIORITY_SYSCALL
#define X2V_PRIORITY_SYSCALL syscall
#endif
#ifndef X2V_PRIORITY_SET
#define X2V_PRIORITY_SET setpriority
#endif
#define PRIORITY_CAPACITY 1024u
enum { PP_READ_OK=1u,PP_APPLIED=2u,PP_ALREADY_HIGH=4u,PP_RESTORED=8u,
       PP_TIMING_VALID=16u,PP_RESTORE_FAILED=32u,PP_CONFLICT=64u,PP_DISABLED=128u };
struct priority_scope {
    int tid,original_nice,read_error,apply_error,restore_error;
    unsigned flags;
};
struct priority_record {
    uint64_t source_us,dispatch_ns;
    uint32_t native_id,callback_index,part_start_us[4],part_us[4],owner_wait_us,part_rows[4],part_chunks[4];
    int32_t original_nice,read_error,apply_error,restore_error;
    uint32_t flags;
    _Atomic uint32_t commit;
    uint32_t padding;
};
_Static_assert(sizeof(struct priority_record)==120,"priority evidence ABI");
struct priority_evidence {
    struct priority_record records[PRIORITY_CAPACITY];
    _Atomic uint32_t reserved,overflow,scopes,read_failed,apply_failed,applied,already_high,restored,restore_failed,conflicts,disabled;
    int boost_enabled;
    _Atomic uint32_t original_nice[40];
    _Atomic int pool_set_error[4],pool_read_error[4],pool_nice[4];
};
static void priority_reset(struct priority_evidence *e)
{
    memset(e->records,0,sizeof e->records);
    atomic_store(&e->reserved,0);atomic_store(&e->overflow,0);
    atomic_store(&e->scopes,0);atomic_store(&e->read_failed,0);
    atomic_store(&e->apply_failed,0);atomic_store(&e->applied,0);
    atomic_store(&e->already_high,0);atomic_store(&e->restored,0);atomic_store(&e->restore_failed,0);
    atomic_store(&e->conflicts,0);atomic_store(&e->disabled,0);
    for(unsigned i=0;i<40;i++)atomic_store(&e->original_nice[i],0);
    /* Pool setup is one-time per source process, deliberately retained. */
}
static int priority_decode_raw(long raw,int *nice)
{
    if(raw<1||raw>40)return 0;
    *nice=20-(int)raw;return 1;
}
static void priority_enter(struct priority_evidence *e,struct priority_scope *s,int tid)
{
    int saved=errno;memset(s,0,sizeof *s);s->tid=tid;s->original_nice=INT32_MIN;
    atomic_fetch_add(&e->scopes,1);
    errno=0;long raw=X2V_PRIORITY_SYSCALL(SYS_getpriority,PRIO_PROCESS,tid);
    if(!priority_decode_raw(raw,&s->original_nice)) {
        s->read_error=errno?errno:EINVAL;atomic_fetch_add(&e->read_failed,1);
    } else {
        s->flags|=PP_READ_OK;
        atomic_fetch_add(&e->original_nice[s->original_nice+20],1);
        if(!e->boost_enabled) {
            s->flags|=PP_DISABLED;atomic_fetch_add(&e->disabled,1);
        } else if(s->original_nice<=-8) {
            s->flags|=PP_ALREADY_HIGH;atomic_fetch_add(&e->already_high,1);
        } else {
            errno=0;
            if(X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)tid,-8)) {
                s->apply_error=errno?errno:EINVAL;atomic_fetch_add(&e->apply_failed,1);
            } else {s->flags|=PP_APPLIED;atomic_fetch_add(&e->applied,1);}
        }
    }
    errno=saved;
}
/* One exit for all prepare_native returns. Preserve prepare's errno. */
static void priority_leave(struct priority_evidence *e,struct priority_scope *s)
{
    int saved=errno;
    if(s->flags&PP_APPLIED) {
        int current=INT32_MIN;errno=0;
        long raw=X2V_PRIORITY_SYSCALL(SYS_getpriority,PRIO_PROCESS,s->tid);
        if(!priority_decode_raw(raw,&current)) {
            s->restore_error=errno?errno:EINVAL;s->flags|=PP_RESTORE_FAILED;
            atomic_fetch_add(&e->restore_failed,1);
        } else if(current!=-8) {
            s->flags|=PP_CONFLICT;atomic_fetch_add(&e->conflicts,1);
        } else {
            errno=0;
            if(X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)s->tid,s->original_nice)) {
                s->restore_error=errno?errno:EINVAL;s->flags|=PP_RESTORE_FAILED;
                atomic_fetch_add(&e->restore_failed,1);
            } else {s->flags|=PP_RESTORED;atomic_fetch_add(&e->restored,1);}
        }
    }
    errno=saved;
}
static void priority_pool_setup(struct priority_evidence *e,unsigned part,int tid)
{
    int saved=errno,nice=INT32_MIN;
    errno=0;int rc=X2V_PRIORITY_SET(PRIO_PROCESS,(id_t)tid,-8);
    atomic_store(&e->pool_set_error[part],rc?(errno?errno:EINVAL):0);
    errno=0;long raw=X2V_PRIORITY_SYSCALL(SYS_getpriority,PRIO_PROCESS,tid);
    int ok=priority_decode_raw(raw,&nice);
    atomic_store(&e->pool_read_error[part],ok?0:(errno?errno:EINVAL));
    atomic_store(&e->pool_nice[part],nice);errno=saved;
}
static uint32_t priority_us(uint64_t ns){return ns/1000u<UINT32_MAX?(uint32_t)(ns/1000u):UINT32_MAX-1u;}
static uint32_t priority_interval(uint64_t begin,uint64_t end){return begin&&end>=begin?priority_us(end-begin):UINT32_MAX;}
static void priority_capture_times(struct priority_record*r,uint64_t dispatch,const uint64_t start[4],const uint64_t end[4],uint64_t wait,const uint32_t rows[4],const uint32_t chunks[4])
{
    if(!r)return;
    r->dispatch_ns=dispatch;
    for(unsigned i=0;i<4;i++){r->part_start_us[i]=priority_interval(dispatch,start[i]);r->part_us[i]=priority_interval(start[i],end[i]);}
    r->owner_wait_us=priority_us(wait);
    for(unsigned i=0;i<4;i++){r->part_rows[i]=rows[i];r->part_chunks[i]=chunks[i];}
    r->flags|=PP_TIMING_VALID;
}
static struct priority_record *priority_record_begin(struct priority_evidence *e,
    uint32_t id,uint64_t source,uint32_t index)
{
    uint32_t i=atomic_fetch_add(&e->reserved,1);
    if(i>=PRIORITY_CAPACITY){atomic_fetch_add(&e->overflow,1);return NULL;}
    struct priority_record*r=&e->records[i];r->native_id=id;r->source_us=source;r->callback_index=index;
    for(unsigned k=0;k<4;k++)r->part_start_us[k]=r->part_us[k]=UINT32_MAX;
    r->owner_wait_us=UINT32_MAX;return r;
}
static void priority_record_end(struct priority_record *r,const struct priority_scope *s)
{
    if(!r)return;
    r->original_nice=s->original_nice;r->read_error=s->read_error;
    r->apply_error=s->apply_error;r->restore_error=s->restore_error;r->flags|=s->flags;
    atomic_store_explicit(&r->commit,1,memory_order_release);
}
static int priority_save(struct priority_evidence *e,const char *path,unsigned pid,unsigned clip)
{
    char tmp[1024];int n=snprintf(tmp,sizeof tmp,"%s.tmp",path);
    if(n<0||(size_t)n>=sizeof tmp)return -1;
    FILE*f=fopen(tmp,"w");if(!f)return -1;
    uint32_t reserved=atomic_load(&e->reserved),used=reserved<PRIORITY_CAPACITY?reserved:PRIORITY_CAPACITY;
    int bad=fprintf(f,"{\"schema\":2,\"phase\":\"priority_and_pool_wall\",\"row_schedule\":\"atomic_chunks_32\",\"pid\":%u,\"clip\":%u,\"capacity\":%u,\"reserved\":%u,\"used\":%u,\"overflow\":%u,\"scopes\":%u,\"read_failed\":%u,\"apply_failed\":%u,\"applied\":%u,\"already_high\":%u,\"restored\":%u,\"restore_failed\":%u,\"conflicts\":%u,\"disabled\":%u,\"boost_enabled\":%d,\"original_nice_counts\":[",pid,clip,PRIORITY_CAPACITY,reserved,used,atomic_load(&e->overflow),atomic_load(&e->scopes),atomic_load(&e->read_failed),atomic_load(&e->apply_failed),atomic_load(&e->applied),atomic_load(&e->already_high),atomic_load(&e->restored),atomic_load(&e->restore_failed),atomic_load(&e->conflicts),atomic_load(&e->disabled),e->boost_enabled)<0;
    for(unsigned i=0;i<40;i++)if(fprintf(f,"%s%u",i?",":"",atomic_load(&e->original_nice[i]))<0)bad=1;
    if(fprintf(f,"],\"pool\":[")<0)bad=1;
    for(unsigned i=1;i<4;i++)if(fprintf(f,"%s{\"part\":%u,\"set_error\":%d,\"read_error\":%d,\"nice\":%d}",i==1?"":",",i,atomic_load(&e->pool_set_error[i]),atomic_load(&e->pool_read_error[i]),atomic_load(&e->pool_nice[i]))<0)bad=1;
    if(fprintf(f,"]}\n")<0)bad=1;
    for(unsigned i=0;i<used;i++) {
        struct priority_record*r=&e->records[i];unsigned commit=atomic_load_explicit(&r->commit,memory_order_acquire);
        if(fprintf(f,"{\"native_id\":%u,\"source_us\":%llu,\"callback_index\":%u,\"dispatch_ns\":%llu,\"part_start_us\":[%u,%u,%u,%u],\"part_us\":[%u,%u,%u,%u],\"owner_wait_us\":%u,\"part_rows\":[%u,%u,%u,%u],\"part_chunks\":[%u,%u,%u,%u],\"original_nice\":%d,\"read_error\":%d,\"apply_error\":%d,\"restore_error\":%d,\"flags\":%u,\"commit\":%u}\n",r->native_id,(unsigned long long)r->source_us,r->callback_index,(unsigned long long)r->dispatch_ns,r->part_start_us[0],r->part_start_us[1],r->part_start_us[2],r->part_start_us[3],r->part_us[0],r->part_us[1],r->part_us[2],r->part_us[3],r->owner_wait_us,r->part_rows[0],r->part_rows[1],r->part_rows[2],r->part_rows[3],r->part_chunks[0],r->part_chunks[1],r->part_chunks[2],r->part_chunks[3],r->original_nice,r->read_error,r->apply_error,r->restore_error,r->flags,commit)<0)bad=1;
    }
    if(fclose(f))bad=1;if(!bad&&rename(tmp,path))bad=1;if(bad)unlink(tmp);
    return bad?-1:0;
}
#endif
