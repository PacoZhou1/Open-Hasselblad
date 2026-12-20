/* Host harness only. The two renderers share an input, A9 pool and metadata.
 * The outer script imports A9's unchanged render() loop and sparse DPC code. */
#include <assert.h>
#include <pthread.h>
#include <stdint.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "prr_view.h"
#include "oem_spotmap.h"
#include "workers.h"
#if !defined(__aarch64__)
#error This test must exercise the ARM NEON path.
#endif
enum { W=3888, H=2912, PAD=3968, N=6 };
typedef void rows_fn(const struct prr_view *,const uint16_t *,int,uint8_t *,int,int);
typedef unsigned fix_fn(const struct prr_view *,const struct prr_dec *,uint8_t *);
extern rows_fn base_rows,trial_rows;
extern fix_fn base_fix,trial_fix;
extern void base_map(const uint32_t *,size_t),trial_map(const uint32_t *,size_t);
static rows_fn *rows;
struct player {
    int threads;
    struct prr_view view;
    struct prr_dec dec;
    struct x2v_worker draw[7];
    uint8_t *rgb;
};
static struct player p;
#define prr_view_rows rows
/* @A9_RENDER@ */
#undef prr_view_rows
static rows_fn *const row_functions[]={base_rows,trial_rows};
static fix_fn *const repairs[]={base_fix,trial_fix};
static uint8_t *images[2];
static uint16_t *frames[N];
static uint32_t rng=0x41ee295b;
static unsigned random_word(void) {
    rng ^= rng << 13; rng ^= rng >> 17; rng ^= rng << 5;
    return rng;
}
static uint64_t clock_ns(void) {
    struct timespec t;
    assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static uint64_t cpu_ns(void) {
    struct timespec t;
    assert(!clock_gettime(CLOCK_PROCESS_CPUTIME_ID,&t));
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static void config(uint16_t *in,int sp,int scale,int bayer,int threads,int gain) {
    const struct prr_dec_meta meta={.bayer=bayer,.wb_red=1.9521f,.wb_blue=2.3816f,
        .gain=gain?2.30f:1.327148f,
        .matrix={.679142f,.232644f,.038684f,.269303f,.953732f,-.223035f,.0519759f,-.295571f,1.33242f}};
    prr_view_setup(&p.view,&meta,W,H,scale,0);
    p.threads=threads;
    p.dec.fva=in; p.dec.width=W; p.dec.height=H;
    p.dec.stride=sp*2; p.dec.frame_bytes=p.dec.stride*H;
}
static size_t length(void) { return (size_t)p.view.out_w*p.view.out_h*3; }
static size_t checked,comparisons,patched,edge_tests;
static void compare_bytes(void) {
    size_t n=length();
    assert(!memcmp(images[0],images[1],n));
    checked+=n; comparisons++;
}
static void check_one(void) {
    unsigned fixed[2];
    for(int j=0;j<2;j++){
        images[j]=malloc(length());assert(images[j]);
        memset(images[j],j ? 0x75:0x3a,length());
        p.rgb=images[j];rows=row_functions[j];render(&p);
    }
    compare_bytes();
    for(int j=0;j<2;j++)fixed[j]=repairs[j](&p.view,&p.dec,images[j]);
    compare_bytes();
    assert(fixed[0]==fixed[1]);patched+=fixed[0];
    free(images[0]);free(images[1]);
}
static void check_boundary(void) {
    /* All vector remainders, the original prefetch boundary and short DPC tiles.
     * Exact allocations leave a redzone right after the final input and output. */
    const int widths[]={1,2,3,4,5,6,7,8,15,20,23,24,25,27,28,485,486,487,488};
    for(unsigned w=0;w<sizeof widths/sizeof *widths;w++) for(int pad=0;pad<=1;pad++) {
        const int width=widths[w],sp=8*width+pad*3;
        const size_t size=(size_t)sp*8;
        uint16_t *r=malloc(size*2);assert(r);
        for(int i=0;i<2;i++){images[i]=malloc(width*3);assert(images[i]);}
        for(int b=0;b<4;b++) {
            config(r,sp,8,b,1,b%2);p.view.out_w=width;p.view.out_h=1;
            for(size_t i=0;i<size;i++)r[i]=(uint16_t)random_word();
            for(int i=0;i<2;i++)row_functions[i](&p.view,r,2*sp,images[i],0,1);
            compare_bytes();edge_tests++;
        }
        free(r);free(images[0]);free(images[1]);
    }
}
static void validate(void) {
    check_boundary();
    for(int i=0;i<N;i++)for(int b=0;b<4;b++){
        config(frames[i],PAD,8,b,3,b&1);check_one();
        config(frames[i],PAD,4,b,3,b&1);check_one();
    }
    const uint32_t sites[]={2*W+2,2*W+3,2*W+30,2*W+31,2*W+32,2*W+3870,2*W+3872,
                            7*W+110,8*W+110,(H-3)*W+W-3};
    size_t n=sizeof sites/sizeof *sites;
    base_map(sites,n);trial_map(sites,n);
    for(int s=0;s<2;s++) {
        const int sp=s?PAD:W;
        uint16_t *f=malloc((size_t)sp*H*2);assert(f);
        for(int mode=0;mode<4;mode++) {
            for(size_t k=0;k<(size_t)sp*H;k++)
                f[k]=mode==0?256:mode==1?65535:mode==2?(uint16_t)random_word():
                    (uint16_t)(k%256==0?0:64512+(random_word()&1023));
            for(size_t i=0;i<n;i++)f[(sites[i]/W)*sp+sites[i]%W]=65535;
            for(int b=0;b<4;b++){
                size_t old=patched;
                config(f,sp,8,b,b+1,b&1);check_one();
                if(mode==0)assert(patched-old>=6);
                if(mode==1)assert(patched==old);
            }
        }
        free(f);
    }
    printf("CHECK,%zu,%zu,%zu,%zu\n",comparisons,checked,patched,edge_tests);
}
static void benchmark(void) {
    uint8_t *storage[2];
    for(int i=0;i<2;i++){storage[i]=malloc((W/8)*(H/8)*3);assert(storage[i]);}
    /* Adjacent runs see the same Bayer frame and same warmed worker pool.
     * Each round rotates both the order and output-storage assignment. */
    for(int section=0;section<4;section++){
        int threads=(section==0 || section==3)?3:1;
        for(int round=-4;round<96;round++) for(int frame=0;frame<N;frame++){
            uint64_t elapsed[2],draw[2],cpu[2];unsigned fixed[2];
            config(frames[frame],PAD,8,0,threads,0);
            int order=(round+frame+section+4)&1;
            for(int i=0;i<2;i++){
                int j=i^order;
                p.rgb=images[j]=storage[j^(((round+4)/2)&1)];
                rows=row_functions[j];
                uint64_t cost=cpu_ns(),start=clock_ns();
                render(&p);
                uint64_t drew=clock_ns();
                fixed[j]=repairs[j](&p.view,&p.dec,p.rgb);
                elapsed[j]=clock_ns()-start;
                cpu[j]=cpu_ns()-cost;
                draw[j]=drew-start;
            }
            compare_bytes();
            assert(fixed[0]==fixed[1]);
            if(round>=0)printf("%d,%d,%d,%d,%d,%llu,%llu,%llu,%llu,%u,%llu,%llu\n",
                section,threads,round,frame,order,
                (unsigned long long)elapsed[0],(unsigned long long)elapsed[1],
                (unsigned long long)draw[0],(unsigned long long)draw[1],fixed[0],
                (unsigned long long)cpu[0],(unsigned long long)cpu[1]);
        }
    }
    free(storage[0]);free(storage[1]);
}
int main(int argc,char **argv){
    assert(argc==2);
    uint32_t n,sites[X2V_DPC_MAX_SITES];
    assert(fread(&n,4,1,stdin)==1 && n>0 && n<=X2V_DPC_MAX_SITES);
    assert(fread(sites,4,n,stdin)==n);
    base_map(sites,n);trial_map(sites,n);
    for(int i=0;i<N;i++) {
        frames[i]=calloc((size_t)PAD*H,2);
        assert(frames[i]);
        for(int y=0;y<H;y++)assert(fread(frames[i]+(size_t)y*PAD,2,W,stdin)==W);
    }
    assert(fgetc(stdin)==EOF);
    if(!strcmp(argv[1],"check"))validate();
    else { assert(!strcmp(argv[1],"bench")); benchmark(); }
    for(int i=0;i<7;i++)x2v_worker_close(&p.draw[i]);
    for(int i=0;i<N;i++)free(frames[i]);
    return 0;
}
