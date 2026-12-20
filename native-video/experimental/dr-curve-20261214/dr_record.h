/* BENCH ONLY: sidecar is independent of both MOV and the runtime settings.
 * A single control-thread owner arms before recording and drains after on_raw
 * callbacks have left. Under prepare_native's fused_mu there is one caller, in
 * source frame order. No allocation, disk I/O, waiting or output pixel writes
 * on that path. Only use the already-verified, read-only XMD adapter. */
#ifndef X2V_DR_RECORD_H
#define X2V_DR_RECORD_H
#include "dr_xmd.h"
#include <errno.h>
enum { DR_SETTLE=8, DR_COUNT=2*DR_PAIR_COUNT, DR_MAGIC=0x31524458 }; /* XDR1 */
struct dr_extras {
    float optical_black, software_white;
    uint32_t dng_black_count;
    int32_t dng_black[4];
    uint32_t bit_depth_status; /* 0 absent; status is not a measured ADC resolution. */
    uint32_t sequence, mov_index;
};
struct dr_trailer {
    uint32_t magic, size, fps, mode, clip, recorded_frames, count, exposure_frame_proven;
    struct dr_extras rows[DR_COUNT];
};
_Static_assert(sizeof(struct dr_extras)==40 && sizeof(struct dr_trailer)==352,"wire layout");
typedef int (*dr_reader)(const void *,struct xmd_snapshot *);
struct dr_record {
    struct dr_batch batch;
    struct dr_trailer trailer;
    dr_reader read;
    unsigned active, seen;
};

static inline int dr_record_begin(struct dr_record *r, unsigned clip, unsigned fps,
                                  unsigned mode, dr_reader read)
{
    if (!clip || !read || r->active || !((mode==17 && (fps==24||fps==25)) ||
        (mode==18 && fps==30) || (mode==20 && fps==50))) return -1;
    if (dr_arm(&r->batch)) return -1;
    /* Fault scratch pages in on the controller, never on the RAW callback. */
    memset(r->batch.samples,0,sizeof r->batch.samples);
    r->trailer=(struct dr_trailer){.magic=DR_MAGIC,.size=sizeof r->trailer,.fps=fps,.mode=mode,
                                   .clip=clip,.count=DR_COUNT};
    r->seen=0;
    r->read=read;
    r->active=1;
    return 0;
}

static inline int dr_field_notes(struct dr_extras *x,const struct xmd_snapshot *s)
{
    for (unsigned i=0;i<XMD_FIELD_COUNT;++i) {
        const struct xmd_field *f=&s->fields[i];
        if (f->state==XMD_ABSENT || (f->tag!=0x4c3 && f->tag!=0x50c)) continue;
        if (f->state!=XMD_COPIED) return -1;
        if (f->tag==0x4c3) {
            if (x->dng_black_count || f->native_type!=5 || f->native_count<1 ||
                f->native_count>4 || f->copied_bytes!=(unsigned)f->native_count*4) return -1;
            x->dng_black_count=(uint32_t)f->native_count;
            memcpy(x->dng_black,f->data,f->copied_bytes);
        } else {
            if (x->bit_depth_status || f->native_type!=2 || f->native_count!=1 ||
                f->copied_bytes!=2) return -1;
            uint16_t v;
            memcpy(&v,f->data,2);
            x->bit_depth_status=v;
        }
    }
    return 0;
}

static inline void dr_record_frame(struct dr_record *r,const void *frame,
    const uint16_t *src, size_t plane_bytes,int width,int height,int stride_bytes,
    uint32_t clip,uint32_t id,uint64_t stamp_us,float optical_black,float software_white)
{
    if (!r->active || atomic_load(&r->batch.state)!=DR_ARMED) return;
    const unsigned ordinal=r->seen++;
    if (ordinal<DR_SETTLE) return;
    unsigned n=r->batch.n;
    int saved=errno;
    struct xmd_snapshot s={0};
    struct dr_meta m;
    if (!frame || clip!=r->trailer.clip || n>=DR_COUNT || ordinal!=n+DR_SETTLE ||
        !(optical_black>0.f && optical_black<software_white && software_white<=65535.f) ||
        r->read(frame,&s) || dr_meta_from_xmd(&s,&m)) goto invalid;
    if (n) {
        const struct dr_meta *p=&r->batch.samples[n-1].m;
        uint64_t dt=stamp_us-p->stamp_us;
        unsigned period=1000000/r->trailer.fps;
        if (id!=p->frame_id+1 || dt<period*9/10 || dt>period*11/10) goto invalid;
    }
    struct dr_extras *x=&r->trailer.rows[n];
    *x=(struct dr_extras){.optical_black=optical_black,.software_white=software_white,
                           .sequence=id,.mov_index=ordinal};
    if (dr_field_notes(x,&s)) goto invalid;
    dr_offer(&r->batch,src,plane_bytes,width,height,stride_bytes,id,stamp_us,&m);
    errno=saved;
    return;
invalid:
    atomic_store(&r->batch.state,DR_REJECTED);
    errno=saved;
}

/* Call only once on the controller AFTER recording && in_flight both reach zero.
 * Success consumes via dr_take; the caller MUST then dr_release, even on IO failure.
 * A lost callback, failed or incomplete clip discards all samples, not the clip. */
static inline const struct dr_sample *dr_record_end(struct dr_record *r,unsigned clip,
    unsigned written,unsigned copied,unsigned lost,unsigned dropped,int error)
{
    if (!r->active) return NULL;
    r->active=0;
    r->read=NULL;
    if (!error && !lost && !dropped && written==copied && clip==r->trailer.clip &&
        written>=DR_SETTLE+DR_COUNT) {
        r->trailer.recorded_frames=written;
        const struct dr_sample *s=dr_take(&r->batch);
        if (s) return s;
    }
    (void)dr_cancel(&r->batch);
    return NULL;
}
#endif
