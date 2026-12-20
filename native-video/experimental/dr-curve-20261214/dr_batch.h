/* Optional bench adapter. No device calls. Single command owner, concurrent
 * borrowed-buffer callbacks. Zero-initialize in static storage, never on the
 * callback stack. Do not arm in production. */
#ifndef X2V_DR_BATCH_H
#define X2V_DR_BATCH_H
#include "dr_tile.h"
#include <stdatomic.h>
enum { DR_IDLE, DR_ARMED, DR_WRITING, DR_READY, DR_REJECTED, DR_OWNED, DR_PAIR_COUNT=4 };

struct dr_meta {
    uint64_t stamp_us;
    uint32_t frame_id;
    float shutter_seconds;
    uint32_t video_iso;
    int32_t analog_raw, digital_raw;
    uint32_t reserved;    /* zero */
};
struct dr_sample {
    struct dr_meta m;
    uint16_t raw[DR_WORDS];
};
_Static_assert(sizeof(struct dr_meta)==32 && sizeof(struct dr_sample)==73760, "wire layout");
struct dr_batch {
    _Atomic unsigned state;
    unsigned n;
    struct dr_sample samples[2*DR_PAIR_COUNT];
};

static inline int dr_arm(struct dr_batch *b)
{
    unsigned expect=DR_IDLE;
    if (!atomic_compare_exchange_strong(&b->state,&expect,DR_OWNED)) return -1;
    b->n=0;
    atomic_store(&b->state, DR_ARMED);
    return 0;
}

/* The caller passes a CPU-owned metadata snapshot with the same source sequence
 * and timestamp; if unavailable, do not arm or call with a fabricated value.
 * A skipped/invalid sample cannot affect the resident's capture return code. */
static inline void dr_offer(struct dr_batch *b, const uint16_t *src, size_t plane_bytes,
                            int width, int height, int stride_bytes, uint32_t id,
                            uint64_t stamp_us, const struct dr_meta *meta)
{
    unsigned expect=DR_ARMED;
    if (!atomic_compare_exchange_strong(&b->state,&expect,DR_WRITING)) return;
    if (b->n>=2*DR_PAIR_COUNT || !meta || !id || !stamp_us || meta->frame_id!=id ||
        meta->stamp_us!=stamp_us || meta->reserved || !meta->video_iso ||
        meta->analog_raw<=0 || meta->digital_raw<=0 ||
        !(meta->shutter_seconds>0.f && meta->shutter_seconds<=1.f/24.f)) goto invalid;
    if (b->n) {
        const struct dr_meta *prev=&b->samples[b->n-1].m;
        if (prev->frame_id>=id || prev->stamp_us>=stamp_us ||
            prev->shutter_seconds!=meta->shutter_seconds ||
            prev->video_iso!=meta->video_iso || prev->analog_raw!=meta->analog_raw ||
            prev->digital_raw!=meta->digital_raw) goto invalid;
    }
    if (x2v_dr_center(b->samples[b->n].raw,DR_WORDS,src,plane_bytes,
                      width,height,stride_bytes)) goto invalid;
    b->samples[b->n++].m=*meta;
    atomic_store(&b->state,b->n==2*DR_PAIR_COUNT ? DR_READY : DR_ARMED);
    return;
invalid:
    atomic_store(&b->state,DR_REJECTED);
}

/* The owner reads or saves exactly sizeof(b->samples), not the atomic state.
 * Never unblock by freeing storage while an in-flight callback still holds it. */
static inline const struct dr_sample *dr_take(struct dr_batch *b)
{
    unsigned expect=DR_READY;
    return atomic_compare_exchange_strong(&b->state,&expect,DR_OWNED) ? b->samples : NULL;
}
static inline int dr_release(struct dr_batch *b)
{
    unsigned expect=DR_OWNED;
    return atomic_compare_exchange_strong(&b->state,&expect,DR_IDLE) ? 0 : -1;
}
/* Cancel on timeout, recording, handoff, mode switch or failure. An in-flight
 * copy returns -1; the command owner retries later, never spin in a callback. */
static inline int dr_cancel(struct dr_batch *b)
{
    unsigned expect=atomic_load(&b->state);
    if (expect==DR_OWNED || expect==DR_WRITING) return -1;
    return atomic_compare_exchange_strong(&b->state,&expect,DR_IDLE) ? 0 : -1;
}
#endif
