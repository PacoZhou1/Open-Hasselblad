/* Link against the archived view and display DPC only, no device decoder. */
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "display_dpc.h"
int repaired(uint16_t *copy,const uint32_t *sites,size_t n) {
    size_t count=0;
    if(n>X2V_DPC_MAX_SITES||
       x2v_dpc_repair(copy,X2V_DPC_W,X2V_DPC_W*X2V_DPC_H,sites,n,display_map.plan,&count))
        return -1;
    return (int)count;
}

int preview(const uint16_t *raw, const float *p, const uint32_t *sites, size_t n,
            unsigned scale, uint8_t *out) {
    if (!raw || !p || !out || !sites || n > X2V_DPC_MAX_SITES ||
        (scale != 4 && scale != 8)) return -1;
    struct prr_dec dec = {.fva=(uint16_t *)raw, .width=X2V_DPC_W, .height=X2V_DPC_H,
        .stride=2*X2V_DPC_W, .frame_bytes=2*X2V_DPC_W*X2V_DPC_H};
    struct prr_dec_meta meta = {.wb_red=p[0],.wb_blue=p[1],.gain=p[11],.bayer=0};
    struct prr_view v;
    memcpy(meta.matrix,p+2,9*sizeof(float));
    prr_view_setup(&v,&meta,dec.width,dec.height,scale,0);
    prr_view_rows(&v,raw,dec.stride,out,0,v.out_h);
    display_map.count=n;
    memcpy(display_map.sites,sites,n*sizeof(*sites));
    return (int)repair_display(&v,&dec,out,&display_map);
}

/* Feed DCTL transfer artifacts as C math without color management. */
#define __DEVICE__ static inline
#define _exp2f exp2f
#define _log2f log2f
#include <math.h>
typedef struct { float r,g,b; } float3;
static inline float3 make_float3(float r,float g,float b) {
    return (float3){r,g,b};
}
#define transform tolog
#include "X2V_Linear_to_LogC4_Curve.dctl"
#undef transform
#define transform fromlog
#include "X2V_LogC4_Curve_to_Linear.dctl"
#undef transform
void curve(const float *x, float *y, int samples, int inverse) {
    for (int i=0; i<samples; i+=3) {
        float3 v=inverse?fromlog(1,1,0,0,x[i],x[i+1],x[i+2]):
            tolog(1,1,0,0,x[i],x[i+1],x[i+2]);
        y[i]=v.r; y[i+1]=v.g; y[i+2]=v.b;
    }
}
