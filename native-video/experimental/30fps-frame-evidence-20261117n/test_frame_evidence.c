#include "frame_evidence.h"
#include <assert.h>
#include <pthread.h>
#include <stdlib.h>
static struct { uint64_t before; struct x2v_frame_evidence trace; uint64_t after; } guarded;
static void *produce(void *arg)
{
    unsigned t=(unsigned)(uintptr_t)arg;
    for(unsigned i=0;i<256;i++) {
        uint32_t ordinal=t*256+i;
        uint32_t id=UINT32_MAX-511u+ordinal;
        struct x2v_fe_record *r=x2v_fe_begin(&guarded.trace,id,
            1000000ull+ordinal*33333ull,2000000ull+ordinal*33333000ull,1,1);
        assert(r);
        x2v_fe_prepare(r,1000,6000,0);
        x2v_fe_outcome(r,X2V_FE_QUEUED);
        x2v_fe_end(r,9000+ordinal);
    }
    return NULL;
}
int main(int argc,char **argv)
{
    assert(argc==2);
    guarded.before=UINT64_C(0x1122334455667788);
    guarded.after=UINT64_C(0x8877665544332211);
    x2v_fe_reset(&guarded.trace);
    pthread_t th[4];
    for(uintptr_t i=0;i<4;i++)assert(!pthread_create(&th[i],NULL,produce,(void*)i));
    for(unsigned i=0;i<4;i++)assert(!pthread_join(th[i],NULL));
    assert(atomic_load(&guarded.trace.reserved)==1024);
    assert(!atomic_load(&guarded.trace.overflow));
    unsigned ids[1024]={0};
    for(unsigned i=0;i<1024;i++) {
        struct x2v_fe_record *r=&guarded.trace.records[i];
        assert(atomic_load_explicit(&r->commit,memory_order_acquire)==1);
        assert(r->callback_index==i);
        uint32_t n=r->native_id-(UINT32_MAX-511u);
        assert(n<1024 && !ids[n]++);
        assert(r->source_us==1000000ull+n*33333ull);
        assert(r->prepare_elapsed_us==5 && !r->prepare_rc);
        assert(r->flags==(X2V_FE_SHAPE|X2V_FE_OVERLAP|X2V_FE_PREPARED|(X2V_FE_QUEUED<<8)));
    }
    assert(!x2v_fe_save(&guarded.trace,argv[1],123,9,30,42,43,99));
    for(unsigned i=0;i<17;i++)assert(!x2v_fe_begin(&guarded.trace,0,0,0,0,0));
    assert(atomic_load(&guarded.trace.reserved)==1041);
    assert(atomic_load(&guarded.trace.overflow)==17);
    char partial[1024];
    assert(snprintf(partial,sizeof partial,"%s.partial",argv[1])<(int)sizeof partial);
    atomic_store(&guarded.trace.records[1023].commit,0);
    assert(!x2v_fe_save(&guarded.trace,partial,123,9,30,42,43,99));
    assert(guarded.before==UINT64_C(0x1122334455667788));
    assert(guarded.after==UINT64_C(0x8877665544332211));
    x2v_fe_reset(&guarded.trace);
    for(unsigned i=0;i<2;i++) {
        struct x2v_fe_record *r=x2v_fe_begin(&guarded.trace,i,0,0,i!=0,0);
        assert(r && !atomic_load(&r->commit));
        assert(r->prepare_rc==X2V_FE_NO_RC && r->prepare_elapsed_us==X2V_FE_NO_PREP);
        assert(!!(r->flags&X2V_FE_METADATA_UNAVAILABLE)==(i==0));
        x2v_fe_outcome(r,i?X2V_FE_NO_SOURCE_SLOT:X2V_FE_INVALID_SHAPE);
        x2v_fe_end(r,8);
        assert(!(r->flags&X2V_FE_PREPARED));
    }
    printf("{\"cases\":3,\"concurrent_callbacks\":1024,\"wrapped_ids\":true,\"overflow_rejected\":17,\"record_bytes\":%zu,\"storage_bytes\":%zu,\"exitcode\":0}\n",sizeof(struct x2v_fe_record),sizeof(struct x2v_frame_evidence));
    return 0;
}
