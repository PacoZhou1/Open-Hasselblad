#include <assert.h>
#include <stdlib.h>
#include <math.h>
#include <stdio.h>
#include "fused_hist.h"
#include "optical.h"
#include "rows.h"
#ifdef X2V_FUSED_50_NR
#include "nr_rows.h"
static struct x2v_nr x2v_frame_nr;
#endif
#include "input_dpc.h"
#include "dependents.h"
#ifdef X2V_FUSED_50_NR
#include "test_row_pool.h"
#endif
#include "../high-iso-20261213/dependent_rows.h"
static uint32_t state=3129842;
static uint16_t random16(void) {
    state=state*1664525u+1013904223u;
    return (uint16_t)(state>>16);
}
int main(void){
    struct prr_pre p;
    struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;
    uint16_t *src=calloc((size_t)g.src_stride_px*g.src_rows,2);
    assert(src && !prr_pre_init(&p,&g,65520,0.375f,1));
    struct x2v_hist_packet packet={0};
    for(int k=0;k<120;k++) {
        packet.nob=0;
        unsigned at=0;
        uint16_t observed[X2V_HIST_OB];
        for(int y=g.ob_y0;y<g.ob_y1;y++)
            for(int j=0;j<2;j++)
                for(int x=g.ob_x[j][0];x<g.ob_x[j][1];x++) {
                    uint16_t v=random16();
                    switch(k%6) {
                      case 0:v=0;break;
                      case 1:v=65535;break;
                      case 2:v=4096+(v%1042)-521;break;
                      case 3:v&=0xfff0;break;
                      case 4:v=v%100<97?4050+v%45:v;break;
                    }
                    src[y*g.src_stride_px+x]=v;
                    if(!((y-g.ob_y0)%9))observed[at++]=v;
                }
        float ref=prr_pre_black(&p,src);
        assert(g50_black(&p,src,NULL)==ref);
        assert(g50_black(&p,src,&packet)==ref);
        assert(at==X2V_HIST_OB && at==packet.nob && !memcmp(observed,packet.ob,sizeof observed));
    }
    printf("120 exact black, %u OB observations/frame\n",packet.nob);
    size_t sz=(size_t)g.dst_stride_px*g.height*2;
    uint16_t *ref=malloc(sz),*opt=malloc(sz);
    assert(ref && opt);
    p.white=64681.0f;
    float blacks[]={0.0f,1.f,255.5f,4096.23f,4000.72f,4321.01f,63210.f,65535.f};
    enum { N=5091 };
    uint32_t sites[N];
    struct x2v_dpc_patch m[N],n[N];
    for(unsigned i=0;i<N;i++){
        unsigned y=2+i*2907/(N-1);
        sites[i]=y*3888+2+(i*163u)%3451;
        if(i && sites[i]<=sites[i-1]) sites[i]=sites[i-1]+2;
    }
    sites[N-1]=2909*3888+3885;
    for(unsigned t=0;t<sizeof blacks/sizeof blacks[0];t++){
        for(int i=0;i<g.src_stride_px*g.src_rows;i++)src[i]=random16();
        memset(opt,0xae,sz);
        memset(ref,0xae,sz);
        prr_pre_rows_scalar(&p,src,ref,blacks[t],0,g.height);
        for(int y=0;y<g.height;y+=32)g50_rows(&p,src,opt,blacks[t],y,y+32);
        assert(!memcmp(ref,opt,sz));
        memset(ref,0xae,sz);
        prr_pre_rows(&p,src,ref,blacks[t],0,g.height);
        assert(!memcmp(ref,opt,sz));
        size_t a,b;
        assert(!x2v_dpc_repair(ref,3968,sz/2,sites,N,m,&a));
        assert(!g50_dpc(&p,src,blacks[t],opt,3968,sites,N,n,&b));
        assert(a==b && !memcmp(ref,opt,sz));
        for(int i=0;i<N;i++)assert(m[i].armed==n[i].armed && (!m[i].armed||m[i].value==n[i].value));
        x2v_refresh_dependents(ref,3968,sz/2,sites,N,m,30,p.class_first);
        g50_dependents(&p,src,blacks[t],opt,3968,sites,N,n);
        assert(!memcmp(ref,opt,sz));
    }
#ifdef X2V_FUSED_50_NR
    size_t touched=0,dep=0;
    for(unsigned r=0;r<8;r++){
        for(int i=0;i<g.src_stride_px*g.src_rows;i++)
            src[i]=4060+(random16()%510)-255;
        for(unsigned i=0;i<N;i++){
            int loc=(sites[i]/3888+32)*3968+16+sites[i]%3888;
            unsigned v=random16();
            if(i%3)src[loc]+=v%4600;
        }
        float black=4050.25f+r;
        x2v_frame_nr=x2v_nr_curve(800u<<(r%5),black);
        x2v_nr_rows(&p,src,ref,black,0,g.height,NULL,x2v_frame_nr,1);
        memcpy(opt,ref,sz);
        size_t a,b;
        assert(!x2v_dpc_repair(ref,3968,sz/2,sites,N,m,&a));
        assert(!g50_dpc(&p,src,black,opt,3968,sites,N,n,&b));
        assert(a==b&&!memcmp(ref,opt,sz));
        touched+=a;
        x2v_refresh_dependents(ref,3968,sz/2,sites,N,m,30,p.class_first);
        dep+=g50_dependents(&p,src,black,opt,3968,sites,N,n);
        assert(!memcmp(ref,opt,sz));
        memset(n,0xac,sizeof n);
        for (int y=0;y<2912;y++)memset(opt+(size_t)y*3968,0x5d,2*3888);
        test_pool(&p,src,opt,black,sites,N,n,a);
        assert(!memcmp(ref,opt,sz));
        for(int i=0;i<N;i++)assert(m[i].armed==n[i].armed && (!m[i].armed||m[i].value==n[i].value));
    }
    assert(touched>100&&dep>100);
    printf("NR exact %zu sites, %zu dependents, 4-worker row plan exact\n",touched,dep);
#endif
    puts("8 exact RAW rasters including 5091-site plans and padding");
    free(ref);free(opt);free(src);
    prr_pre_free(&p);
    return 0;
}
