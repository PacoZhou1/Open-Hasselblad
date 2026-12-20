/* Fixed scene-referred mapping, matching audit-hdr/photo_bridge.py.
 * The SDR path is the original B5 code; HDR never reads its RGB results. */
#include "hdr_frame.h"
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "display_dpc.h"

static const float to_p3[9]={
    2.493496912f,-.931383618f,-.402710784f,
    -.829488970f,1.762664060f,.023624686f,
    .035845830f,-.076172389f,.956884524f};
static const float to_srgb[9]={
    3.2404542f,-1.5371385f,-.4985314f,
    -.969266f,1.8760108f,.041556f,.0556434f,-.2040259f,1.0572252f};
static const float p3_to_2020[9]={
    .753833034f,.198597369f,.047569597f,
    .045743849f,.941777220f,.012478931f,
    -.001210340f,.017601717f,.983608623f};
static inline float dot3(const float *m,const float *v) {
    return m[0]*v[0]+m[1]*v[1]+m[2]*v[2];
}
static inline float peak3(const float *x) {
    return fmaxf(x[0],fmaxf(x[1],x[2]));
}
static inline float unit(float x) {return fminf(1.f,fmaxf(x,0.f));}
static inline uint32_t hlg10(float linear) {
    float y=unit(linear);
    float c=y<1.f/12.f?sqrtf(3.f*y):.17883277f*logf(12.f*y-.28466892f)+.55991073f;
    return (uint32_t)lrintf(1023.f*unit(c));
}

/* Every phase sum is over exactly four photosites, independent of CFA. */
static inline void paint(const uint32_t q[4],int clipped,const struct prr_dec_meta *m,
                         struct hdr_frame *out,int i) {
    const int b=m->bayer;
    const float scale=m->gain/65279.f;
    const float raw[3]={(q[b]*.25f-256.f)*scale*m->wb_red,
        ((q[b^1]+q[b^2])*.125f-256.f)*scale,(q[b^3]*.25f-256.f)*scale*m->wb_blue};
    float xyz[3],p3[3],rgb[3];
    for(int j=0;j<3;j++)xyz[j]=dot3(m->matrix+3*j,raw);
    for(int j=0;j<3;j++){
        p3[j]=dot3(to_p3+3*j,xyz);
        rgb[j]=dot3(to_srgb+3*j,xyz);
    }
    /* Apply only the B5 phase-based false-colour protection, not the SDR
     * shoulder/clamp. Keep the true peak of the bright neutral. */
    float peak=peak3(p3);
    const float fade=dr_fade(rgb,peak3(rgb),q,.25f);
    out->negative_p3+=p3[0]<0 || p3[1]<0 || p3[2]<0;
    out->faded+=fade>0;
    out->above_white+=peak>1.f;
    out->fully_clipped+=clipped;
    const float d=fmaxf(0.f,peak-.625f);
    const float ratio=fmaxf(1.f,(.625f+d)/(.625f+d/(1.f+d/.375f)));
    const float stops=log2f(ratio);
    out->gain_limited+=stops>4.f;
    const uint8_t gain=(uint8_t)lrintf(unit(stops*.25f)*255.f);
    for(int j=0;j<3;j++){
        p3[j]=fmaxf(0.f,p3[j]*(1.f-fade)+peak*fade);
        out->base[3*i+j]=(uint8_t)lrintf(255.f*powf(unit(p3[j]/ratio),1.f/2.2f));
        out->gain[3*i+j]=gain;
    }
    if(out->hlg) {
        const float k=exp2f(unit(stops*.25f)*out->h-out->h)/ratio;
        uint32_t word=3u<<30;
        for(unsigned j=0;j<3;j++)word|=hlg10(dot3(p3_to_2020+3*j,p3)*k)<<(j*10);
        out->hlg[i]=word;
    }
}

static int usable_matrix(const struct prr_dec_meta *m) {
    const float *a=m->matrix;
    float det=a[0]*(a[4]*a[8]-a[5]*a[7])-a[1]*(a[3]*a[8]-a[5]*a[6])+
              a[2]*(a[3]*a[7]-a[4]*a[6]);
    return fabsf(det)>1e-9f && m->gain>0 && m->wb_red>0 && m->wb_blue>0 &&
           m->sensel_range==65279 && m->width==X2V_DPC_W && m->height==X2V_DPC_H;
}

static int valid_inputs(const struct prr_dec *d,const struct prr_dec_meta *m,size_t count) {
    if (!d || !m || !d->fva || d->sync_rc || d->width!=X2V_DPC_W || d->height!=X2V_DPC_H ||
        d->stride<X2V_DPC_W*2 || d->stride%2 || d->frame_bytes/(size_t)d->stride<X2V_DPC_H ||
        count>X2V_DPC_MAX_SITES || m->bayer>3 || d->bayer!=m->bayer) return 0;
    if(!isfinite(m->gain)||!isfinite(m->wb_red)||!isfinite(m->wb_blue)||
       m->gain>1024.f||m->wb_red>32.f||m->wb_blue>32.f) return 0;
    for(int i=0;i<9;i++)if(!isfinite(m->matrix[i])||fabsf(m->matrix[i])>16.f)return 0;
    return 1;
}

int hdr_render(const struct prr_dec *d,const struct prr_dec_meta *m,
               const uint32_t *sites,size_t n,struct hdr_frame *out) {
    if(!out)return -1;
    out->ready=0;
    if(!valid_inputs(d,m,n) || (n && !sites))return -1;
    struct display_map *map=calloc(1,sizeof *map);
    if(!map)return -1;
    if(n)memcpy(map->sites,sites,n*sizeof *sites);
    map->count=n;
    struct prr_view sdr;
    prr_view_setup(&sdr,m,d->width,d->height,4,0);
    prr_view_rows(&sdr,d->fva,d->stride,out->sdr,0,HDR_H);
    out->repairs=repair_display(&sdr,d,out->sdr,map);
    const size_t sp=(size_t)d->stride/2;
    /* B5's sparse SDR rerender consumes its plan. Recompute against the same
     * immutable decoder plane so HDR sees precisely the same corrections. */
    if(x2v_dpc_plan(d->fva,sp,d->frame_bytes/2,map->sites,n,map->plan)) {
        free(map);return -1;
    }
    out->above_white=out->gain_limited=out->negative_p3=out->faded=out->fully_clipped=0;
    out->ready=1;
    if(!usable_matrix(m) || (out->hlg && (!isfinite(out->h)||out->h<0||out->h>4))) {
        free(map);return HDR_ONLY_SDR;
    }
    uint16_t strip[4][X2V_DPC_W];
    unsigned changed=0;
    size_t first=0;
    for(int y=0;y<X2V_DPC_H;y+=4) {
        const uint16_t *r[4];
        for(int j=0;j<4;j++)r[j]=d->fva+sp*(y+j);
        int copied=0;
        while(first<n && map->sites[first]<(unsigned)(y+4)*X2V_DPC_W) {
            const size_t a=first++;
            if(!map->plan[a].armed)continue;
            if(!copied) {
                for(int j=0;j<4;j++) {
                    memcpy(strip[j],r[j],sizeof strip[j]);r[j]=strip[j];
                }
                copied=1;
            }
            unsigned at=map->sites[a];
            strip[at/X2V_DPC_W-(unsigned)y][at%X2V_DPC_W]=map->plan[a].value;
            ++changed;
        }
        for(int x=0;x<X2V_DPC_W;x+=4) {
            uint32_t sums[4]={0};
            int clipped=1;
            for(int j=0;j<4;j++)for(int k=0;k<4;k++) {
                uint16_t code=r[j][x+k];
                sums[(j&1)*2+(k&1)]+=code;
                clipped&=code>=65408;
            }
            paint(sums,clipped,m,out,(y/4)*HDR_W+x/4);
        }
    }
    free(map);
    if(changed!=out->repairs){out->ready=0;return -1;}
    out->ready=2;
    return 0;
}
