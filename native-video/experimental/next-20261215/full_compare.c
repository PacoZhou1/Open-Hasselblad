/* Full preprocessing pass with 3 persistent workers and caller participation.
   The real callback and the PRR device are deliberately outside this timing. */
#ifndef NSITES
#define NSITES 5091
#endif
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <pthread.h>
#include "fused_hist.h"
#include "oem_spotmap.h"

typedef float route(struct prr_pre*,const uint16_t*,uint16_t*,struct x2v_hist_packet*,
    unsigned,const uint32_t*,struct x2v_dpc_patch*,size_t*);
extern route before,after;
static route *run[2]={before,after};

static struct prr_pre pre;
static uint16_t raw[2946*3968],out[2][2912*3968];
static struct x2v_hist_packet packet[2];
static struct x2v_dpc_patch patch[2][NSITES];
static uint32_t sites[NSITES];
static pthread_t threads[3];
static pthread_mutex_t mu=PTHREAD_MUTEX_INITIALIZER;
static pthread_cond_t next=PTHREAD_COND_INITIALIZER,done=PTHREAD_COND_INITIALIZER;
static unsigned pending,iteration;
static void (*func)(int);

static void *worker(void *arg) {
    unsigned last=0;
    pthread_mutex_lock(&mu);
    for(;;) {
        while(last==iteration)pthread_cond_wait(&next,&mu);
        last=iteration;
        void (*f)(int)=func;
        if(!f)break;
        pthread_mutex_unlock(&mu);
        f((int)(intptr_t)arg);
        pthread_mutex_lock(&mu);
        if(!--pending)pthread_cond_signal(&done);
    }
    pthread_mutex_unlock(&mu);
    return NULL;
}
void pool_run(void (*f)(int)) {
    pthread_mutex_lock(&mu);
    func=f;pending=3;iteration++;
    pthread_cond_broadcast(&next);
    pthread_mutex_unlock(&mu);
    if(!f)return;
    f(0);
    pthread_mutex_lock(&mu);
    while(pending)pthread_cond_wait(&done,&mu);
    pthread_mutex_unlock(&mu);
}
static uint64_t now(void) {
    struct timespec t;assert(!clock_gettime(CLOCK_MONOTONIC,&t));
    return (uint64_t)t.tv_sec*1000000000u+t.tv_nsec;
}
int main(int argc,char **argv) {
    assert(argc>=3);
    struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;
    assert(!prr_pre_init(&pre,&g,64681,0,1));
#ifdef SITE_FILE
    FILE *map=fopen(SITE_FILE,"rb");
    assert(map && fread(sites,1,sizeof sites,map)==sizeof sites && fgetc(map)==EOF && !ferror(map));
    assert(!fclose(map));
#else
    for(unsigned i=0;i<NSITES;i++){
        unsigned y=2+i*2907/(NSITES-1);
        sites[i]=y*3888+2+(i*163u)%3451;
        if(i&&sites[i]<=sites[i-1])sites[i]=sites[i-1]+2;
    }
    sites[(NSITES-1)]=2909*3888+3885;
#endif
    for(intptr_t i=0;i<3;i++)assert(!pthread_create(&threads[i],NULL,worker,(void*)(i+1)));
    const int bench=!strcmp(argv[1],"timed");
    memset(out,0xa5,sizeof out);
    for(int k=2;k<argc;k++){
        FILE *fp=fopen(argv[k],"rb");assert(fp);
        assert(fread(raw,1,sizeof raw,fp)==sizeof raw&&fgetc(fp)==EOF&&!ferror(fp));
        assert(!fclose(fp));
        for(int j=-4;j<(bench?48:4);j++){
            const int sample=!!(j&1),first=((j+4)/4+k)&1;
            const unsigned iso=(j&2)?6400:400;
            if(!bench&&j==0)for(int i=0;i<NSITES;i+=5)
                raw[(32+sites[i]/3888)*3968+16+sites[i]%3888]=65408;
            float black[2];size_t stats[2][2];uint64_t dt[2];
            for(int n=0;n<2;n++){
                int a=first^n;
                uint64_t t=now();
                black[a]=run[a](&pre,raw,out[a],sample?&packet[a]:NULL,iso,sites,patch[a],stats[a]);
                dt[a]=now()-t;
            }
            assert(black[0]==black[1] && black[0]>=1024 && black[0]<=8192);
            assert(!memcmp(out[0],out[1],sizeof out[0]));
            assert(!memcmp(stats[0],stats[1],sizeof stats[0]));
            assert(!memcmp(patch[0],patch[1],sizeof patch[0]));
            if(sample){
                assert(!memcmp(packet[0].values,packet[1].values,sizeof packet[0].values));
                assert(!memcmp(packet[0].rows,packet[1].rows,sizeof packet[0].rows));
                assert(!memcmp(packet[0].ob,packet[1].ob,sizeof packet[0].ob));
            }
            if(!bench&&j>=0) assert(stats[0][0]>0&&stats[0][1]>0);
            if(j>=0)printf("%d %u %d %d %zu %zu %llu %llu\n",k-2,iso,sample,first,
                stats[0][0],stats[0][1],(unsigned long long)dt[0],(unsigned long long)dt[1]);
        }
    }
    pool_run(NULL);
    for(int i=0;i<3;i++)assert(!pthread_join(threads[i],NULL));
    prr_pre_free(&pre);
    return 0;
}
