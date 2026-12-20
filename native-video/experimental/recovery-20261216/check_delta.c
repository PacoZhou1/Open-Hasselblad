#include "residual.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
static void check(uint32_t g,uint32_t b) {
    struct delta50 p;
    assert(make_delta50(&p,g,b));
    uint16_t out[8];
    uint16x8_t v={0,1,2,3,4,5,6,7};
    for(unsigned x=0;x<65536;x+=8) {
        vst1q_u16(out,delta50_apply(v,&p));
        for(unsigned i=0;i<8;i++){
            int64_t n=(int64_t)(x+i)*g-b+16384;
            unsigned y=n<0?0:n>=65536ll*32768?65535:(unsigned)n/32768;
            if(out[i]!=y){
                fprintf(stderr,"mismatch g=%u b=%u x=%u expected=%u got=%u\n",g,b,x+i,y,out[i]);
                abort();
            }
        }
        v=vaddq_u16(v,vdupq_n_u16(8));
    }
}
int main(void) {
    struct delta50 d;
    assert(!make_delta50(&d,32768,0));
    assert(!make_delta50(&d,65535,256));
    assert(!make_delta50(&d,34010,UINT32_MAX));
    unsigned pairs=0;
    for(unsigned black=0;black<=8192;black++){
        double b=black+(black%10)*.0927;
        uint32_t g=(uint32_t)floor(65279.*32768./(64681.-b)+.5);
        double off=floor(b*g+.5)-(256<<15);
        check(g,off>0?(unsigned)off:0);
        pairs++;
    }
    for(unsigned k=1;k<=4096;k*=2) {
        check(k+32768,0);check(k+32768,135045157);check(k+32768,1u<<29);pairs+=3;
    }
    printf("%u transforms x 65536 integer inputs: exact\n",pairs);
}
