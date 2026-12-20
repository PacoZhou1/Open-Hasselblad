#include <assert.h>
#include "nr_rows.h"
#include "body_map.h"
#include "shadow.h"
static struct x2v_nr x2v_frame_nr;
#include "input_dpc.h"
#include "dependents.h"
static uint32_t sites[X2V_DPC_MAX_SITES];
static struct prr_pre p={.g=PRR_PRE_GEOM_MODE21,.class_first=5,.white=64681.f};
static uint16_t src[3968*2946],out[3968*2912];
static void point(unsigned site,unsigned iso,unsigned floor,int value,int dx,int dy,int expect){
    unsigned y=site/3888,x=site%3888;
    assert(y>10&&y<2900&&x>14&&x<3860&&y%6!=5);
    uint16_t *pos=src+3968*(y+32)+x+16;
    for(int j=-8;j<=8;j++) for(int i=-8;i<=8;i++)pos[3968*j+i]=(uint16_t)(floor+4096);
    *pos=(uint16_t)(value+4096);
    if(dx||dy)pos[3968*dy+dx]=*pos;
    x2v_frame_nr=x2v_nr_curve(iso,4096);
    size_t changed=0;
    struct x2v_dpc_patch result;
    assert(g50_dpc(&p,src,4096,out,3968,&site,1,&result,&changed)==0);
    if((int)changed!=expect)fprintf(stderr,"phase=%u extra=%d iso=%u floor=%u value=%d dx=%d dy=%d expected=%d actual=%zu\n",
                y%6,shadow_known(site),iso,floor,value,dx,dy,expect,changed);
    assert((int)changed==expect && result.armed==expect);
    if(expect && !floor && !dx && !dy){
        struct x2v_g50_transform xf=g50_transform(&p,4096);
        unsigned bg=g50_value(4096,xf);
        unsigned target=bg;
#if SOFT_RULE
        if(value==1200){
            unsigned start=g50_value((unsigned)value+4096,xf);
            unsigned gap=start-bg;
            assert(gap>512&&gap<1536);
            target=bg+((1536-gap)*gap+512)/1024;
            assert(target>bg && target<start);
        }
#endif
        assert(out[y*3968+x]==target && result.value==target);
    }
    if(expect && y%2 && y%6!=5 && !floor && !dx && !dy){
        unsigned dst_y=y%6==1?y-2:y+2;
        out[dst_y*3968+x]=65535;
        assert(g50_dependents(&p,src,4096,out,3968,&site,1,&result)==1);
        unsigned clean=g50_value(4096,g50_transform(&p,4096));
        assert(out[dst_y*3968+x]==(clean+(unsigned)result.value+1)/2);
    }
}
int main(int argc,char **argv){
    assert(argc==3);
    FILE *f=fopen(argv[1],"rb");
    assert(f&&fread(sites,4,5091,f)==5091&&!fclose(f));
    size_t n=5091;
    assert(shadow_load(sites,&n,argv[2])==42&&n==5133);
    unsigned a=0,b=0,upper=0,lower=0;
    for(unsigned i=0;i<n;i++){
        unsigned y=sites[i]/3888,x=sites[i]%3888;
        if(y<=10||y>=2900||x<=14||x>=3860||y%6==5||(x%2)!=(y%2))continue;
        if(shadow_known(sites[i])){
            a=sites[i];
            if(y%6==1)upper=a;
            if(y%6==3)lower=a;
        }else b=sites[i];
    }
    assert(a&&b&&upper&&lower);
    for(unsigned i=0;i<2;i++){
        unsigned q=i?lower:upper;
        int step=i?4:-4;
        point(q,6400,0,3000,0,0,INDEPENDENT);
        point(q,6400,0,1200,0,0,WEAK);
        point(q,6400,0,3000,0,step,0);
        point(q,6400,0,3000,2,step,0);
        point(q,6400,0,3000,0,-step/2,0);
    }
    point(a,6400,0,1200,0,0,WEAK);
    point(b,6400,0,1200,0,0,0);
    point(a,400,0,1200,0,0,0);
    point(a,0,0,1200,0,0,0);
    point(a,6400,1100,2300,0,0,0);
    point(a,6400,0,400,0,0,0);
#if SOFT_RULE
    assert(soft_weight(a,768,256,6400)==0 && soft_weight(a,1280,256,6400)==512);
    assert(soft_weight(a,1792,256,6400)==1024 && soft_weight(b,1792,256,6400)==0);
    assert(soft_weight(a,1280,256,400)==0 && soft_weight(a,2225,1025,6400)==0);
    assert(soft_apply(1280,256,512)==768);
#endif
    point(b,400,0,3000,0,0,INDEPENDENT||!((b/3888)&1));
    point(a,400,0,3000,0,0,INDEPENDENT||!((a/3888)&1));
    point(a,6400,0,1200,2,0,0);
    point(a,6400,0,1200,-2,0,0);
    point(a,6400,0,1200,2,(a/3888)%6==3?-2:2,0);
    assert(shadow_load(sites,&n,argv[2])==-1&&!shadow_count);
    point(a,6400,0,1200,0,0,0);
    return 0;
}
