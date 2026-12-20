/* Host regression with simulated opaque slots. No camera/thread integration. */
#include <assert.h>
#include <pthread.h>
#include <sched.h>
#include <stdio.h>
#include "handoff.h"

static struct lw_ring ring;
static uint16_t source[2912*3968],q[4*N];
static uint8_t reference_pair[2][4*N],dest[4*N];
static _Atomic unsigned done;
static unsigned consumed;

static struct lw_ticket stamp(unsigned id,unsigned epoch) {
    struct lw_ticket s={epoch,id*20000,id,id,
        {1.f,1.f,.7141116f,.1032353f,.1331231f,.2757776f,.8515739f,-.1273514f,
         .1016372f,-.420501f,1.407694f,1.f}};
    s.m[11]=(id&1)?1.f:3.f;
    return s;
}

static void paint(unsigned which) {
    uint16_t v=(which&1)?12345:45000;
    for(size_t i=0;i<sizeof source/2;i++)source[i]=v;
}
static void check(const struct lw_ticket *s) {
    assert(s->id>0 && s->m[11]==((s->id&1)?1.f:3.f));
    assert(!memcmp(dest,reference_pair[s->id&1],sizeof dest));
}

static void *read_side(void *ignored) {
    (void)ignored;
    for (;;) {
        struct lw_ticket s;
        unsigned last=atomic_load(&done);
        if (lw_consume(&ring,99999,&s,dest,sizeof dest)) {
            check(&s); consumed++;
        } else if(last) break;
        else sched_yield();
    }
    return NULL;
}

int main(void) {
    lw_init(&ring);
    for(unsigned i=0;i<2;i++){
        paint(i);
        struct lw_ticket a=stamp(i+2,1);
        assert(!lw_sample(source,3968,2912*3968,q,4*N,8));
        assert(!lw_render(q,4*N,a.m,reference_pair[i],4*N,ring.lut));
    }
    assert(memcmp(reference_pair[0],reference_pair[1],4*N)!=0);
    struct lw_ticket out,s=stamp(1,1);
    assert(!lw_offer(&ring,&s,source,2912*3968,1,0)); /* epoch withdrawn */
    lw_epoch(&ring,1);
    assert(!lw_offer(&ring,&s,source,2912*3968,0,0)); /* invalid gain or guard */
    paint(1);
    assert(lw_offer(&ring,&s,source,2912*3968,1,0));
    assert(!lw_offer(&ring,&s,source,2912*3968,1,0)); /* duplicate */
    s=stamp(2,1);
    paint(2);
    assert(!lw_offer(&ring,&s,source,2912*3968,1,40000));
    assert(lw_offer(&ring,&s,source,2912*3968,1,0));
    s=stamp(3,1);
    paint(3);
    assert(!lw_offer(&ring,&s,source,2912*3968,1,0)); /* full, no wait */
    assert(lw_consume(&ring,100,&out,dest,4*N));
    assert(out.id==2);
    check(&out); /* independent of overwritten source */
    assert(!lw_fresh(&ring,&out,out.monotonic_us+100001));
    assert(lw_offer(&ring,&s,source,2912*3968,1,0));
    lw_epoch(&ring,2);
    assert(!lw_fresh(&ring,&out,200));
    assert(!lw_consume(&ring,200,&out,dest,4*N));
    s=stamp(4,2);
    assert(lw_offer(&ring,&s,source,2912*3968,1,0));
    assert(!lw_consume(&ring,100005,&out,dest,4*N));
    s=stamp(5,2); s.m[11]=0;
    assert(lw_offer(&ring,&s,source,2912*3968,1,0));
    assert(!lw_consume(&ring,200,&out,dest,4*N));
    pthread_t reader;
    assert(!pthread_create(&reader,NULL,read_side,NULL));
    unsigned accepted=0;
    for(unsigned i=1;i<=48;i++) {
        unsigned e=3+i/12;
        lw_epoch(&ring,e);
        s=stamp(i,e);
        paint(i);
        accepted+=lw_offer(&ring,&s,source,2912*3968,1,0);
    }
    atomic_store(&done,1);
    assert(!pthread_join(reader,NULL));
    assert(consumed>0 && consumed<=accepted);
    printf("{\"ring_bytes\":%zu,\"one_pair_bytes\":%zu,\"submitted\":%u,\"consumed\":%u}\n",
           sizeof ring,sizeof dest,accepted,consumed);
    return 0;
}
