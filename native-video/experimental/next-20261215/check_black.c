/* Compare both black and sampled OB values before looking at timing. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <time.h>
#include "fused_hist.h"
#include "optical.h"
#include "ob_packed.h"
static struct x2v_hist_packet a,b;
static uint16_t in[2946*3968];
static uint32_t scratch[4096];
static uint32_t seed=2991;
static uint16_t draw(unsigned i,unsigned k) {
    seed=1664525*seed+1013904223;unsigned u=seed>>16;
    switch(k%10) {
        case 0:return 0;
        case 1:return 65535;
        case 2:return u;
        case 3:return (uint16_t)((u%233)+4020);
        case 4:return i%2?16383:16384;
        case 5:return i%5==0?65535:65532;
        case 6:return u&65520;
        case 7:return ((i%2)?0:65535);
        case 8:return 4096;
        default:return (uint16_t)(u%100?4096:(i&1?65000:256));
    }
}
static uint64_t ns(void){
    struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return t.tv_sec*1000000000ull+t.tv_nsec;
}
static void populate(unsigned k){
    unsigned i=0;
    for(int y=40;y<2940;y++)for(int q=0;q<2;q++)for(int x=0;x<12;x++){
        in[y*3968+2+q*3904+x]=draw(i++,k);
    }
    assert(i==69600);
}
int main(int argc,char **argv) {
    (void)argv;
    struct prr_pre pre={.g=PRR_PRE_GEOM_MODE21,.hist=scratch,.ob_bias=.375f};
    for(int k=0;k<140;k++){
        populate(k);
        a.nob=b.nob=0;
        float left=g50_black(&pre,in,&a),right=ob_packed(&pre,in,&b);
        assert(!memcmp(&left,&right,sizeof left));
        assert(a.nob==b.nob && b.nob==7752);
        assert(!memcmp(a.ob,b.ob,a.nob*sizeof(*a.ob)));
        assert(g50_black(&pre,in,NULL)==ob_packed(&pre,in,NULL));
    }
    if(argc<2)return 0;
    if(argc==3){
        FILE *file=fopen(argv[2],"rb");
        assert(file && fread(in,1,sizeof in,file)==sizeof in && fgetc(file)==EOF);
        fclose(file);
        a.nob=b.nob=0;
        float before=g50_black(&pre,in,&a),after=ob_packed(&pre,in,&b);
        assert(before==after && a.nob==7752 && b.nob==a.nob &&
               !memcmp(a.ob,b.ob,b.nob*sizeof(*b.ob)));
        fprintf(stderr,"%.6f\n",before);
    }
    for(int i=-48;i<512;i++){
        if(argc!=3)populate((i&2)?3:9);
        a.nob=b.nob=0;
        float value[2];int packet=i&4;
        uint64_t dt[2];
        for(int j=0;j<2;j++){
            unsigned x=(j+i)&1;
            uint64_t start=ns();
            value[x]=x?ob_packed(&pre,in,packet?&b:NULL):g50_black(&pre,in,packet?&a:NULL);
            dt[x]=ns()-start;
        }
        assert(value[0]==value[1]);
        if(i>=0)printf("%d %llu %llu\n",!!packet,(unsigned long long)dt[0],(unsigned long long)dt[1]);
    }
    return 0;
}
