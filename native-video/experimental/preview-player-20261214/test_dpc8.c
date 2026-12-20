#include <stdlib.h>
#include <assert.h>
#include <stdio.h>
#include "display_dpc.h"
enum {W=X2V_DPC_W,H=X2V_DPC_H};
static unsigned total_sites=0,visible=0;
static struct prr_dec decoder;
static int cmp(const void *a,const void*b) {
    uint32_t x=*(const uint32_t*)a,y=*(const uint32_t*)b;
    return (x>y)-(x<y);
}
static void trial(int phase,int stride) {
    size_t samples=(size_t)stride*H;
    size_t pixels=(size_t)(W/8)*(H/8);
    uint16_t *raw=malloc(2*samples),*copy=malloc(2*samples);
    uint8_t *dest=malloc(3*pixels),*orig=malloc(3*pixels),*expected=malloc(3*pixels);
    assert(raw&&copy&&dest&&orig&&expected);
    for(unsigned y=0;y<H;y++)
        for(unsigned x=0;x<stride;x++) {
            unsigned base=y%45<14?256:(y%45<28?18000:57500);
            raw[(size_t)y*stride+x]=x<W?(base+((x*17+y*41)%407)):0xa55a;
        }
    uint32_t *sites=display_map.sites;
    size_t n=0;
    for(unsigned y=2;y<H-2;y+=43)
        for(unsigned x=2;x<W-2;x+=73)sites[n++]=y*W+x;
    for(unsigned y=H-5;y<=H-3;y++)
        for(unsigned x=W-19;x<W-2;x+=5)sites[n++]=y*W+x;
    sites[n++]=5*W+4;sites[n++]=7*W+31;sites[n++]=8*W+32;
    qsort(sites,n,sizeof *sites,cmp);
    for(size_t i=0;i<n;i++){
        assert(!i || sites[i]>sites[i-1]);
        raw[(size_t)(sites[i]/W)*stride+sites[i]%W]=65535;
    }
    display_map.count=n;
    decoder.width=W;decoder.height=H;decoder.stride=stride*2;
    decoder.frame_bytes=2*samples;decoder.fva=raw;
    struct prr_view v;
    struct prr_dec_meta m={.wb_red=1.95f,.wb_blue=2.31f,.bayer=phase,.gain=1.32f};
    prr_view_setup(&v,&m,W,H,8,0);
    memcpy(copy,raw,2*samples);
    prr_view_rows(&v,raw,decoder.stride,dest,0,H/8);
    memcpy(orig,dest,pixels*3);
    decoder.sync_rc=1;
    assert(!repair_display(&v,&decoder,dest,&display_map));
    decoder.sync_rc=0;
    decoder.frame_bytes=2*samples-1;
    assert(!repair_display(&v,&decoder,dest,&display_map));
    decoder.frame_bytes=2*samples;
    assert(!memcmp(orig,dest,pixels*3));
    unsigned applied=repair_display(&v,&decoder,dest,&display_map);
    assert(!memcmp(copy,raw,samples*2));
    size_t reference=0;
    assert(!x2v_dpc_repair(copy,stride,samples,sites,n,display_map.plan,&reference));
    assert(reference==applied && applied>2000);
    prr_view_rows(&v,copy,decoder.stride,expected,0,H/8);
    assert(memcmp(orig,expected,pixels*3));
    assert(!memcmp(expected,dest,pixels*3));
    for(size_t i=0;i<pixels*3;i++)if(orig[i]!=dest[i])visible++;
    total_sites+=applied;
    free(orig);free(dest);free(copy);free(raw);free(expected);
}
int main(void){
    for(int p=0;p<4;p++)for(int pad=0;pad<=80;pad+=80)trial(p,W+pad);
    printf("%u %u\n",total_sites,visible);
}
