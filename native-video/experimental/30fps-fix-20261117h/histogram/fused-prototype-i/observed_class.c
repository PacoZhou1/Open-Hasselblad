/* Generated observation-only variant; original object remains off fastpath. */
#include "fused_hist.h"
#include <math.h>
#if defined(__aarch64__) && !defined(X2V_FORCE_SCALAR)
#include <arm_neon.h>
#endif
#define PRR_RANGE 65279.0
#define PRR_PEDESTAL 256
struct lin { uint32_t gq, off; };

static struct lin lin_for(const struct prr_pre *p, float black)
{
    double span = (double)p->white - black;
    if (span < 1024.0)
        span = 1024.0;
    double gq = floor(PRR_RANGE * 32768.0 / span + 0.5);
    if (gq > 65535.0)
        gq = 65535.0;
    double off = floor(black * gq + 0.5) - (double)(PRR_PEDESTAL << 15);
    struct lin l = { (uint32_t)gq, off > 0.0 ? (uint32_t)off : 0u };
    return l;
}

static int class_row(const struct prr_pre *p, int r)
{
    return p->class_first >= 0 && r >= p->class_first && (r - p->class_first) % 6 == 0;
}

static inline uint16_t lin1(uint32_t v, struct lin l)
{
    uint64_t t = (uint64_t)v * l.gq;
    t = t > l.off ? t - l.off : 0;
    t = (t + 16384) >> 15;
    return (uint16_t)(t > 65535 ? 65535 : t);
}

void x2v_observed_class_rows_scalar(const struct prr_pre *p, const uint16_t *src, uint16_t *dst, float black, int row_begin, int row_end, struct x2v_hist_packet *packet)
{
    struct lin l = lin_for(p, black);
    const size_t two = 2 * (size_t)p->g.src_stride_px;
    for (int r = row_begin; r < row_end; r++) {
        const uint16_t *s = src + (size_t)(p->g.y0 + r) * p->g.src_stride_px + p->g.x0;
        uint16_t *d = dst + (size_t)r * p->g.dst_stride_px;
        int sample=x2v_hist_sample_row(packet,r);
        if (class_row(p, r)) {
            for (int x=0;x<p->g.width;x++) {
                uint32_t v=(((p->g.x0 + x) & 1) ? (((uint32_t)s[x - two] + s[x + two] + 1) >> 1) : s[x]);
                d[x]=lin1(v,l);
                if(sample && (x&31)<2 && x-(x&31)+1<p->g.width) {
                    size_t at=((size_t)(r/32)*packet->columns+(unsigned)x/32)*4+(unsigned)(r&1)*2+(unsigned)(x&1);
                    packet->values[at]=(uint16_t)v;
                }
            }
        } else {
            for (int x=0;x<p->g.width;x++) {
                uint32_t v=s[x];d[x]=lin1(v,l);
                if(sample && (x&31)<2 && x-(x&31)+1<p->g.width) {
                    size_t at=((size_t)(r/32)*packet->columns+(unsigned)x/32)*4+(unsigned)(r&1)*2+(unsigned)(x&1);
                    packet->values[at]=(uint16_t)v;
                }
            }
        }
        x2v_hist_mark_row(packet,r);
    }
}

#if defined(__aarch64__) && !defined(X2V_FORCE_SCALAR)
static inline uint16x8_t lin8(uint16x8_t v, uint16x4_t g, uint32x4_t off)
{
    uint32x4_t lo = vqsubq_u32(vmull_u16(vget_low_u16(v), g), off);
    uint32x4_t hi = vqsubq_u32(vmull_u16(vget_high_u16(v), g), off);
    return vqrshrn_high_n_u32(vqrshrn_n_u32(lo, 15), hi, 15);
}

#endif

void x2v_observed_class_rows(const struct prr_pre *p, const uint16_t *src, uint16_t *dst, float black, int row_begin, int row_end, struct x2v_hist_packet *packet)
{
#if defined(__aarch64__) && !defined(X2V_FORCE_SCALAR)
    struct lin l = lin_for(p, black);
    uint16x4_t g = vdup_n_u16((uint16_t)l.gq);
    uint32x4_t off = vdupq_n_u32(l.off);
    const size_t two = 2 * (size_t)p->g.src_stride_px;
    for (int r = row_begin; r < row_end; r++) {
        const uint16_t *s = src + (size_t)(p->g.y0 + r) * p->g.src_stride_px + p->g.x0;
        uint16_t *d = dst + (size_t)r * p->g.dst_stride_px;
        if (!class_row(p, r)) {
            if (!x2v_hist_sample_row(packet,r)) {
                for (int x = 0; x < p->g.width; x += 8)
                    vst1q_u16(d + x, lin8(vld1q_u16(s + x), g, off));
            } else {
                for (int x=0;x<p->g.width;x+=8) {
                    uint16x8_t observed=vld1q_u16(s+x);
                    vst1q_u16(d+x,lin8(observed,g,off));
                    if(!(x&31) && x+1<p->g.width) x2v_hist_put2(packet,r,x,vgetq_lane_u16(observed,0),vgetq_lane_u16(observed,1));
                }
                x2v_hist_mark_row(packet,r);
            }
            continue;
        }
        if (!x2v_hist_sample_row(packet,r)) {
        /* Four streams outrun the camera's hardware prefetcher: without these the class rows cost
         * ~50% of the frame. */
        for (int x = 0; x < p->g.width; x += 8) {
            __builtin_prefetch(s + x - two + 128);
            __builtin_prefetch(s + x + two + 128);
            uint16x8_t m = vrhaddq_u16(vld1q_u16(s + x - two), vld1q_u16(s + x + two));
            /* Only absolute odd columns in the class row are defective. Keep measured G. */
            uint16x8_t mask = {0,65535,0,65535,0,65535,0,65535};
            if (p->g.x0 & 1) mask = vmvnq_u16(mask);
            m = vbslq_u16(mask, m, vld1q_u16(s + x));
            vst1q_u16(d + x, lin8(m, g, off));
        }
        } else {
        /* Four streams outrun the camera's hardware prefetcher: without these the class rows cost
         * ~50% of the frame. */
        for (int x = 0; x < p->g.width; x += 8) {
            __builtin_prefetch(s + x - two + 128);
            __builtin_prefetch(s + x + two + 128);
            uint16x8_t m = vrhaddq_u16(vld1q_u16(s + x - two), vld1q_u16(s + x + two));
            /* Only absolute odd columns in the class row are defective. Keep measured G. */
            uint16x8_t mask = {0,65535,0,65535,0,65535,0,65535};
            if (p->g.x0 & 1) mask = vmvnq_u16(mask);
            m = vbslq_u16(mask, m, vld1q_u16(s + x));
            vst1q_u16(d + x, lin8(m, g, off));
            if(!(x&31) && x+1<p->g.width) x2v_hist_put2(packet,r,x,vgetq_lane_u16(m,0),vgetq_lane_u16(m,1));
        }
        x2v_hist_mark_row(packet,r);
        }
    }
#else
    x2v_observed_class_rows_scalar(p, src, dst, black, row_begin, row_end, packet);
#endif
}
