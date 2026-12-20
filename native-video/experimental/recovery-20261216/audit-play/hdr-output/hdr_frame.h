#ifndef X2V_HDR_FRAME_H
#define X2V_HDR_FRAME_H
#include <stdint.h>
#include <stddef.h>
#include "prr_dec.h"

enum { HDR_W=972, HDR_H=728, HDR_N=HDR_W*HDR_H, HDR_ONLY_SDR=1 };
/* Caller owns the output and the decoder remains read-only. The 10-bit
 * precomposite is optional; it must be regenerated if headroom changes. */
struct hdr_frame {
    uint8_t sdr[HDR_N*3], base[HDR_N*3], gain[HDR_N*3];
    uint32_t *hlg;
    unsigned repairs, above_white, gain_limited, negative_p3, faded, fully_clipped;
    float h;
    int ready;
};
/* 0 paired HDR + B5 SDR, 1 valid SDR only, -1 no valid frame. */
int hdr_render(const struct prr_dec *d, const struct prr_dec_meta *m,
               const uint32_t *sites, size_t count, struct hdr_frame *out);
int hdr_publish(const char *dir, unsigned serial, unsigned frame_index,const struct hdr_frame *out);
#endif
