/* Bounded arithmetic comparison using generated pixels, no camera interaction. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdint.h>
#include <time.h>
#include "runs.h"
#define N (sizeof(runs)/sizeof(runs[0]))
#define STRIDE 3968u
static uint64_t clock_ns(void) {
    struct timespec t;
    clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
int main(int argc,char **argv,char **env) {
    (void)argv;(void)env;
    if(argc!=1)return 2;
    const size_t n=(ROWS+40)*STRIDE;
    const size_t outn=ROWS*STRIDE;
    uint16_t *src=0,*ref=0,*dst=0;
    if(posix_memalign((void**)&src,64,n*2)||posix_memalign((void**)&ref,64,outn*2)||
       posix_memalign((void**)&dst,64,outn*2))return 3;
    const unsigned iso[]={800,1230,1600,3200,6400,12672,12800,25600,409600};
    const float black[]={1024.0f,4056.5f,8191.9f};
    uint32_t seed=0x5e069;
    for(size_t i=0;i<n;++i) {
        seed^=seed<<13;seed^=seed>>17;seed^=seed<<5;
        switch((i/STRIDE)%6){
            case 0:src[i]=seed;break;
            case 1:src[i]=3816+(seed%544);break;
            case 2:src[i]=7810+(seed%3540);break;
            case 3:src[i]=11384+(int)(seed%7)-3;break;
            case 4:src[i]=(i*13)&0xffff;break;
            default:src[i]=((i&47)==0)?65535:4064u+(seed%64)*16;break;
        }
    }
    memset(dst,0xab,outn*2);
    memset(ref,0xab,outn*2);
    for(unsigned j=0;j<sizeof iso/sizeof*iso;j++){
        float b=black[j%3];
        runs[0](src,ref,iso[j],b);
        for(unsigned i=1;i<N;i++){
            runs[i](src,dst,iso[j],b);
            if(memcmp(dst,ref,outn*2)){
                fprintf(stderr,"mismatch %s iso=%u\n",names[i],iso[j]);
                return 4;
            }
        }
    }
    printf("MATCH %u rows %u variants %u gains\n",ROWS,(unsigned)N,(unsigned)(sizeof iso/sizeof *iso));
    for(unsigned k=0;k<36;k++){
        for(unsigned j=0;j<N;j++){
            unsigned i=(k+((k/9)%2?5:4)*j)%N;
            uint64_t t=clock_ns();
            runs[i](src,dst,12672,4056.5f);
            printf("%s %u %llu\n",names[i],k,(unsigned long long)(clock_ns()-t));
        }
    }
    free(dst);free(ref);free(src);
    return 0;
}
