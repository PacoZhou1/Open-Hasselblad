/* Integrate actual player loop, scheduler and MOV reader, with a simulated decoder.
 * Only the time-consuming decode is stubbed. Run with a real local PRR sample. */
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <time.h>
static double ms;
static int fake_clock(int id, struct timespec *t) {
    (void)id;
    long long n=llround(ms*1000000);
    t->tv_sec=n/1000000000; t->tv_nsec=n%1000000000;
    return 0;
}
#define clock_gettime fake_clock
#define main prr_main
#include "prr_play.c"
#undef main
#undef clock_gettime
static double cost;
int prr_dec_open(struct prr_dec *d, uint32_t n, int sync) {
    (void)sync;
    d->stream_cap=n; d->sva=malloc(n); return !d->sva;
}
void prr_dec_close(struct prr_dec *d) { free(d->sva); }
int prr_dec_decode(struct prr_dec *d, uint32_t n, struct prr_dec_meta *m) {
    (void)m;
    assert(n>8 && !memcmp(d->sva+4,"prrf",4));
    ms+=cost;return 0;
}
void prr_view_setup(struct prr_view *v,const struct prr_dec_meta *m,int w,int h,int s,float ev){
    (void)m;(void)w;(void)h;(void)s;(void)ev;v->out_w=v->out_h=2;
}
void prr_view_rows(const struct prr_view *v,const uint16_t *b,int s,uint8_t *o,int a,int z) {
    (void)v;(void)b;(void)s;(void)a;(void)z;
    memset(o,127,12);
}
int main(int argc,char **argv) {
    assert(argc==3);
    struct player p={.threads=1,.scale=4,.ahead_idx=-1};
    snprintf(p.dir,sizeof p.dir,"%s",argv[2]);
    for (int run=0;run<5;run++) {
        cost=0;ms=1000;
        open_clip(&p,argv[1]);
        assert(p.phase==PH_PLAYING && p.count>=6 && p.fps>20);
        if (run>=3) {
            /* Clock stress only: replay the real sample headers on a 10s timeline. */
            join_read(&p);
            int original=p.count;
            p.mv.count=p.count=(int)(10*p.fps);
            p.duration=p.count/p.fps;
            p.mv.offsets=realloc(p.mv.offsets,p.count*sizeof *p.mv.offsets);
            p.mv.sizes=realloc(p.mv.sizes,p.count*sizeof *p.mv.sizes);
            for (int k=0;k<p.count;k++) {
                p.mv.offsets[k]=p.mv.offsets[k%original];
                p.mv.sizes[k]=64;
            }
        }
        int before=atomic_load(&p.published);
        double period=1000/p.fps;
        int paused=0;
        while (p.phase==PH_PLAYING) {
            if (ms<p.next_ms) ms=p.next_ms+0.00001;
            cost=run==1 || run==4 ? period*1.65:period*0.75;
            tick_play(&p); join_write(&p);
            if (run==2 && !paused && p.index==2) {
                apply_cmd(&p,"pause\n"); ms+=8000; tick_play(&p);
                assert(p.index==2 && p.phase==PH_PAUSED);
                apply_cmd(&p,"resume\n");paused=1;
            }
        }
        const int shown=atomic_load(&p.published)-before+1;
        assert(p.phase==PH_ENDED && p.index==p.count-1 && shown+p.skipped==p.count);
        assert(run==1 || run==4 ? p.skipped>0:p.skipped==0);
        assert(fabs(p.elapsed_ms-p.duration*1000)<=2*period);
        printf("fps=%.3f case=%d shown=%d skipped=%d active_ms=%.2f duration_ms=%.2f\n",
                p.fps,run,shown,p.skipped,p.elapsed_ms,p.duration*1000);
        apply_cmd(&p,"stop\n");assert(p.phase==PH_IDLE && !p.reading && !p.writing);
    }
    free(p.ppm);return 0;
}
