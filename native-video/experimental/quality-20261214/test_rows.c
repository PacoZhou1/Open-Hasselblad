/* Scalar oracle independent of the fused NEON implementation. */
#include <assert.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include "rows.h"
enum { W=3888, H=2912, S=3968 };
static uint16_t raw[S * 2946], out[S * H];
static struct x2v_hist_packet pkt;
static unsigned read_bayer(int full,int r,int x) {
    const uint16_t *s=raw+(32+r)*S+16+x;
    if (r%6!=5 || (!full&&!(x&1)))return *s;
    return ((unsigned)s[-2*S]+s[2*S]+1)/2;
}
static unsigned ref(int full,int r,int x,struct x2v_nr m){
    const unsigned c=read_bayer(full,r,x);
    if(x<8||x>=W-8||c>=m.black+7328)return c;
    unsigned a=read_bayer(full,r,x-2),b=read_bayer(full,r,x+2);
    int gate=m.base+(c>m.black?(c-m.black)/16:0);
    if((unsigned)gate>m.limit)gate=m.limit;
    if(abs((int)a-(int)c)>=gate||abs((int)b-(int)c)>=gate)return c;
    return (a+c*6+b+4)/8;
}
int main(void) {
    struct prr_pre p={.g=PRR_PRE_GEOM_MODE21,.class_first=5,.white=64681.f};
    assert(!x2v_nr_curve(0,4096).iso&&!x2v_nr_curve(799,4096).iso);
    assert(!x2v_nr_curve(3200,NAN).iso&&!x2v_nr_curve(820000,4096).iso);
    const unsigned rates[]={800,1600,2510,6400,204800};
    unsigned rnd=40994;
    for(size_t i=0; i<sizeof(raw)/2;i++){
        rnd=1664525*rnd+1013904223;
        unsigned q=rnd>>16;
        raw[i]=(i/S)%11?((i%S)/640*1600+(q%31)*16+3808):
            (i%13==1 ? 65535 : i%13==0 ? 0 : q);
    }
    unsigned changed=0;
    for(int full=0;full<2;full++)for(int j=0;j<5;j++){
        float black=4055.25f+j;
        const struct x2v_nr m=x2v_nr_curve(rates[j],black);
        assert(m.iso==rates[j]&&m.limit<=312&&m.base<=176&&m.base>0);
        memset(&pkt,0,sizeof(pkt)); pkt.columns=122;pkt.cell_rows=91;
        memset(out,0x5a,sizeof(out));
        for(int r=0;r<H;r+=369)x2v_nr_rows(&p,raw,out,black,r,r+369<H?r+369:H,&pkt,m,full);
        const long long g=llround(65279.*32768./(64681.-black));
        const long long bias=llround((double)black*g)-(256<<15);
        for(int r=0;r<H;r++){
            for(int x=0;x<W;x++){
                unsigned c=ref(full,r,x,m);
                changed+=c!=read_bayer(full,r,x);
                long long v=c*g-bias;
                unsigned expected=v<=0?0:(unsigned)((v+16384)/32768);
                if(expected>65535)expected=65535;
                if(out[r*S+x]!=expected){
                    fprintf(stderr,"row=%d x=%d full=%d ref=%u orig=%u gain=%lld bias=%lld expected=%u seen=%u\n",
                       r,x,full,c,read_bayer(full,r,x),g,bias,expected,out[r*S+x]);return 1;
                }
                if(r%32<2&&x%32<2) {
                    int pos=((r/32)*122+x/32)*4+(r%2)*2+x%2;
                    assert(pkt.values[pos]==read_bayer(full,r,x));
                }
            }
            for(int x=W;x<S;x++)assert(out[r*S+x]==0x5a5a);
        }
        for(unsigned k=0;k<X2V_HIST_ROWS;k++)assert(pkt.rows[k]==1);
    }
    assert(changed>1000000);
    printf("PASS %u samples, %u filtered, histogram before NR, pitch padding untouched\n",10*W*H,changed);
}
