/* Optional daylight proxy for clipped green only. No frame history.
 * Inputs: white-balanced camera RGB (before the colour matrix), with
 * positive metadata gain already applied, and SAME-CELL CFA statistics
 * after DPC. green_max is the brightest individual green sample, NOT a
 * phase mean. rb_peak is max(meanR,meanB) BEFORE WB (span 65279, black 256).
 * Return a multiplier for the existing dr_fade computed from the ORIGINAL
 * Rec.709 and phase sums. Matrix-transform the adjusted camera RGB, then
 * apply that fade toward its peak before display rolloff. This is a colour
 * estimate for daylight, NOT a recovery of scene truth or extra sensor DR.
 * Do not call from RGB-only, histogram-only or auto-exposure paths. */
#ifndef X2V_GREEN_20261217_H
#define X2V_GREEN_20261217_H
#include <math.h>
static inline float x2v_green_s(float v,float a,float b)
{
    float t=fmaxf(0.f,fminf(1.f,(v-a)/(b-a)));
    return t*t*(3.f-2.f*t);
}
static inline float x2v_green_adjust(float *rgb,float gain,float green_max,float rb_peak)
{
    if(green_max<=64512.f || rb_peak>=65408.f || !(gain>0.f)) return 1.f;
    float r=rgb[0]/gain, g=rgb[1]/gain, b=rgb[2]/gain;
    float lo=fminf(r,b);
    if(lo<=.36f || g<=.30f) return 1.f;
    float w=x2v_green_s(green_max,64512.f,65408.f)*x2v_green_s(lo,.36f,.68f)
           *x2v_green_s(g,.30f,.65f)*x2v_green_s(lo/fmaxf(r,b),.34f,.53f)
           *(1.f-x2v_green_s(rb_peak,59648.f,65408.f));
    if(w<=0.f) return 1.f;
    float warm=x2v_green_s(lo,.90f,1.25f)*x2v_green_s(r/b,.72f,1.08f);
    /* A bright, balanced red+blue with near-uniform green at the rail
     * could also be a pastel emitter. Let the old protection decide.
     * Ease out before the second colour clips to avoid an abrupt handoff. */
    w*=1.f-warm*x2v_green_s(lo,1.20f,1.375f)*x2v_green_s(g,.80f,.97f);
    float estimate=fminf(1.85f*g,sqrtf(r*b));
    rgb[1]+=gain*w*fmaxf(0.f,estimate-g);
    return 1.f-w*(1.f-warm);
}
#endif
