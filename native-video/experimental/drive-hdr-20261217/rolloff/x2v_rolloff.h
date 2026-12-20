/* X2V 2026-12-17. Display-only, no camera state, no pixel history.
 * Inputs are finite scene-linear RGB after WB, exposure, matrix, and the
 * optional same-frame CFA guard. Reference grey is 0.18. Never feed YUV,
 * Bayer, log/gamma/HLG code, or an already mapped/limited preview.
 *
 * Encode gamma22(max(0, rgb) * scale) into the P3 base. Store gain as
 * a scalar UNORM (repeat in RGB if needed). Same OEM capacity [0,4] EV.
 * Decode in linear light: baseLinear * exp2(gain * H), H in [0,4] EV.
 * For the HLG encoding stage only, convert primaries and divide by 2^H.
 * SDR: use scale alone on linear RGB in the intended SDR primaries.
 */
#ifndef X2V_ROLLOFF_20261217_H
#define X2V_ROLLOFF_20261217_H
#include <math.h>

struct x2v_roll { float scale, gain; };

/* Strictly increasing; value, first and second derivatives join the
 * identity at 1/2. F'(x) = (12*x - 5)/(4*x - 1)^3 above the knee. */
static inline float x2v_roll_peak(float x)
{
    if (x <= .5f) return x;
    float t = 4.f*x - 1.f;
    return 1.f - (3.f*x - 1.f)/(t*t);
}
static inline float x2v_roll_scale(float peak)
{
    return peak <= .5f ? 1.f : x2v_roll_peak(peak)/peak;
}
/* Same C2 shoulder, moved to 12..16. Preserve 0..12 at full headroom;
 * reserve the last quarter for details approaching/exceeding the limit. */
static inline float x2v_roll_full(float x)
{
    return x <= 12.f ? x : 8.f + 8.f*x2v_roll_peak((x-8.f)*.125f);
}
static inline struct x2v_roll x2v_roll_pair(float peak)
{
    struct x2v_roll r = {1.f, 0.f};
    if (peak > .5f) {
        float base = x2v_roll_peak(peak);
        float full = x2v_roll_full(peak);
        r.scale = base / peak;
        r.gain = fminf(1.f, fmaxf(0.f, .25f * log2f(full / base)));
    }
    return r;
}

/* Optional host/firmware fast path: 3,074 floats = 12,296 B. Build once
 * before publishing to workers. Linear interpolation of monotone peaks,
 * not scale, avoids a drop at quantization steps. The second range is for
 * unusually hot speculars. Use the analytic function outside the table. */
enum { X2V_ROLL_FAR = 1024, X2V_ROLL_END = 1536 };
struct x2v_roll_lut { float peak[X2V_ROLL_END+1], gain[X2V_ROLL_END+1]; };
static inline void x2v_roll_init(struct x2v_roll_lut *t)
{
    for (int i=0; i<=X2V_ROLL_END; ++i) {
        float x = i <= X2V_ROLL_FAR ? .5f + i*(1.f/256.f) :
                  4.5f + (i-X2V_ROLL_FAR)*(1.f/32.f);
        t->peak[i] = x2v_roll_peak(x);
        t->gain[i] = x2v_roll_pair(x).gain;
    }
}
static inline struct x2v_roll x2v_roll_fast(const struct x2v_roll_lut *t, float x)
{
    if (!(x > .5f && x < 20.5f)) return x2v_roll_pair(x);
    float a = x < 4.5f ? (x-.5f)*256.f : X2V_ROLL_FAR + (x-4.5f)*32.f;
    /* A binary32 input one ULP below the endpoint can round up. */
    int i = a < X2V_ROLL_END ? (int)a : X2V_ROLL_END-1;
    float u = a-i;
    struct x2v_roll r = {
        (t->peak[i] + u*(t->peak[i+1]-t->peak[i]))/x,
        t->gain[i] + u*(t->gain[i+1]-t->gain[i])
    };
    return r;
}
#endif
