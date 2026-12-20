/* Offline half-pixel merge. No camera ABI, device control or file deletion.
 * Frame indices follow Auto6. The signs are IMAGE displacement, not IBIS
 * motor commands. The caller validates a static scene and registers it. */
#ifndef X2V_AUTO6_H
#define X2V_AUTO6_H
#include <stdint.h>
#include <stddef.h>
enum x2v_plane { X2V_R, X2V_G1, X2V_B, X2V_G2 };
struct x2v_auto6 {
    unsigned width, height;     /* even active crop in source pixels */
    uint8_t plane[4];           /* sensor CFA, row major, in this crop */
    int dx, dy;                 /* dx is +/-1; only dy=-1 supported */
    void *ctx;
    /* Return a borrowed, unpacked and calibrated active row of uint16_t.
     * It must stay valid until read() is next called for the same frame. */
    const uint16_t *(*read)(void *ctx, unsigned frame, unsigned row);
    /* Accept two GRBG rows: caller must consume before returning success. */
    int (*emit)(void *ctx, unsigned first_row, const uint16_t *pixels, size_t count);
};
size_t x2v_auto6_workspace(unsigned width);
int x2v_auto6_merge(const struct x2v_auto6 *src);
/* Host comparison only. Same callback lifetime as the base merge. */
size_t x2v_auto6_detail_workspace(unsigned width);
int x2v_auto6_detail(const struct x2v_auto6 *src);
#endif
