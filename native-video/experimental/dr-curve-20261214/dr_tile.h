/* Optional, idle bench only. Call once on an already CPU-synchronized, read-only
 * MODE21 source. Reject any unknown layout. Destination is caller-owned scratch,
 * never aliases the image. No locks, I/O, image mutation, allocation or clock reads.
 * Save exposure/gain and source sequence/time separately, for this SAME frame. */
#ifndef X2V_DR_TILE_H
#define X2V_DR_TILE_H
#include <stdint.h>
#include <stddef.h>
#include <string.h>
enum { DR_N = 192, DR_X = 1864, DR_Y = 1392, DR_WORDS = DR_N * DR_N };
static inline int x2v_dr_center(uint16_t *dst, size_t dst_words, const uint16_t *src,
                                size_t bytes, int cols, int rows, int stride_bytes)
{
    if (!dst || !src || cols != 3920 || rows != 2946 || stride_bytes != 7936 ||
        bytes != 7936u*2946u || dst_words < DR_WORDS) return -1;
    /* The source dimensions are fixed above; prevent any accidental overlap. */
    const uintptr_t d=(uintptr_t)dst, s=(uintptr_t)src;
    if ((d|s)&1 || (d>=s ? d-s<bytes : s-d<DR_WORDS*sizeof *dst)) return -1;
    for (unsigned row=0; row<DR_N; ++row)
        memcpy(dst + row*DR_N, src + (DR_Y + row)*3968u + DR_X, DR_N*sizeof *dst);
    return 0;
}
#endif
