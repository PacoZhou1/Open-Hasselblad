/* Host-only, single producer / single consumer, bounded newest-frame queue.
 * No calls from camera firmware. Source memory is borrowed only in offer().
 * The consumer owns the destination image until both textures are retired. */
#include <stdatomic.h>
#include "livewatch.c"

enum { LW_FREE,LW_FILLING,LW_READY,LW_READING };
struct lw_ticket {
    uint64_t epoch,source_us,monotonic_us;
    uint32_t id;
    float m[12];
};
struct lw_cell {
    _Atomic unsigned state;
    struct lw_ticket stamp;
    uint16_t phase[4*N];
};
struct lw_ring {
    struct lw_cell cells[2];
    _Atomic uint64_t epoch;
    uint8_t lut[65536];
    struct lw_ticket last_offer; /* producer only */
    uint64_t last_epoch; uint32_t last_id; /* consumer only */
};

static void lw_init(struct lw_ring *r) {
    memset(r,0,sizeof *r);
    atomic_init(&r->epoch,0);
    for (int i=0;i<2;i++)atomic_init(&r->cells[i].state,LW_FREE);
    lw_lut(r->lut);
}
/* The owner supplies a new unique nonzero epoch after each mode or clip
 * transition. Zero withdraws permission, but does not free in-use buffers. */
static void lw_epoch(struct lw_ring *r,uint64_t epoch) {
    atomic_store_explicit(&r->epoch,epoch,memory_order_release);
}

static int lw_offer(struct lw_ring *r,const struct lw_ticket *s,const uint16_t *plane,
                    size_t samples,int valid,unsigned min_step_us) {
    if (!valid || !s || !s->id || !s->source_us || !s->monotonic_us || !s->epoch ||
        s->epoch!=atomic_load_explicit(&r->epoch,memory_order_acquire))return 0;
    const struct lw_ticket *p=&r->last_offer;
    if(p->epoch==s->epoch && (p->id>=s->id || p->source_us>=s->source_us ||
        p->monotonic_us>=s->monotonic_us || s->source_us-p->source_us<min_step_us))return 0;
    for(int i=0;i<2;i++){
        unsigned z=LW_FREE;
        struct lw_cell *c=&r->cells[i];
        if(!atomic_compare_exchange_strong_explicit(&c->state,&z,LW_FILLING,
                    memory_order_acquire,memory_order_relaxed))continue;
        c->stamp=*s;
        if(lw_sample(plane,3968,samples,c->phase,4*N,8) ||
           atomic_load_explicit(&r->epoch,memory_order_acquire)!=s->epoch) {
            atomic_store_explicit(&c->state,LW_FREE,memory_order_release);
            return 0;
        }
        r->last_offer=*s;
        atomic_store_explicit(&c->state,LW_READY,memory_order_release);
        return 1;
    }
    return 0;
}

static int lw_fresh(const struct lw_ring *r,const struct lw_ticket *s,uint64_t now_us) {
    return s->epoch && s->epoch==atomic_load_explicit(&r->epoch,memory_order_acquire) &&
           now_us>=s->monotonic_us && now_us-s->monotonic_us<=100000;
}

/* One non-blocking drain on the consumer. Only the freshest eligible item
 * survives. Caller MUST recheck lw_fresh at the actual presentation boundary. */
static int lw_consume(struct lw_ring *r,uint64_t now_us,struct lw_ticket *out,
                      uint8_t *pair,size_t capacity) {
    struct lw_cell *best=NULL;
    memset(out,0,sizeof *out);
    for(int i=0;i<2;i++){
        struct lw_cell *c=&r->cells[i];
        unsigned z=LW_READY;
        if(!atomic_compare_exchange_strong_explicit(&c->state,&z,LW_READING,
                    memory_order_acquire,memory_order_relaxed))continue;
        const struct lw_ticket *s=&c->stamp;
        if (lw_fresh(r,s,now_us) && (s->epoch!=r->last_epoch || s->id>r->last_id) &&
            (!best || s->epoch!=best->stamp.epoch || s->id>best->stamp.id)) {
            if (best)atomic_store_explicit(&best->state,LW_FREE,memory_order_release);
            best=c;
        }else atomic_store_explicit(&c->state,LW_FREE,memory_order_release);
    }
    if (!best)return 0;
    int ok=lw_render(best->phase,4*N,best->stamp.m,pair,capacity,r->lut)==0 &&
           lw_fresh(r,&best->stamp,now_us);
    if(ok) {
        *out=best->stamp;
        r->last_epoch=out->epoch;
        r->last_id=out->id;
    }
    atomic_store_explicit(&best->state,LW_FREE,memory_order_release);
    return ok;
}
