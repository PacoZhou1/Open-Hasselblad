#include "dynamic_rows.h"
#include "fused_hist.h"
#include "stats_layout.h"
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
int base30_init(struct prr_pre*,const struct prr_pre_geom*,float,float,int);
void base30_free(struct prr_pre*);
float base30_black(struct prr_pre*,const uint16_t*);
void base30_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int);
static const struct x2v_pre_ops ops={base30_black,base30_rows,1};
struct shared {
    struct x2v_row_schedule schedule;
    pthread_mutex_t mu;
    pthread_cond_t done;
    int pending,allow_late,late_done;
    _Atomic unsigned visits[2912];
    unsigned rows[4],chunks[4];
    struct prr_pre *pre;
    const uint16_t *src;
    uint16_t *dst;
    float black;
    struct x2v_hist_packet *packet;
};
struct job {struct shared*s;unsigned part;};
static void run_rows(struct job*j)
{
    struct shared*s=j->s;unsigned first,last;
    while(x2v_rows_take(&s->schedule,(unsigned)s->pre->g.height,&first,&last)) {
        assert(first<last&&last<=2912&&last-first<=32);
        for(unsigned r=first;r<last;r++)assert(!atomic_fetch_add(&s->visits[r],1));
        x2v_fused_rows(&ops,s->pre,s->src,s->dst,s->black,(int)first,(int)last,s->packet);
        s->rows[j->part]+=last-first;s->chunks[j->part]++;
    }
}
static void *worker(void *arg)
{
    struct job*j=arg;struct shared*s=j->s;
    if(j->part==3){pthread_mutex_lock(&s->mu);while(!s->allow_late)pthread_cond_wait(&s->done,&s->mu);pthread_mutex_unlock(&s->mu);}
    run_rows(j);
    pthread_mutex_lock(&s->mu);
    if(j->part==3)s->late_done=1;
    if(!--s->pending)pthread_cond_broadcast(&s->done);
    pthread_mutex_unlock(&s->mu);return NULL;
}
static void one_case(const char *file)
{
    struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;
    size_t source_bytes=(size_t)g.src_stride_px*g.src_rows*2,destination_bytes=(size_t)g.dst_stride_px*g.height*2;
    uint16_t*src=malloc(source_bytes),*copy=malloc(source_bytes),*fixed=malloc(destination_bytes),*dynamic=malloc(destination_bytes);
    struct x2v_hist_packet *a=malloc(sizeof*a),*b=malloc(sizeof*b);
    assert(src&&copy&&fixed&&dynamic&&a&&b);
    if(file){FILE*f=fopen(file,"rb");assert(f&&fread(src,1,source_bytes,f)==source_bytes);assert(fgetc(f)==EOF);fclose(f);}
    else {
        const uint16_t codes[]={0,1,15,16,1023,1024,64671,64681,65534,65535};
        for(size_t i=0;i<source_bytes/2;i++)src[i]=codes[(i+i/3968)%10];
        for(int y=g.ob_y0;y<g.ob_y1;y++)for(int k=0;k<2;k++)for(int x=g.ob_x[k][0];x<g.ob_x[k][1];x++)src[(size_t)y*g.src_stride_px+x]=(uint16_t)(1024+16*((x+y)%31));
    }
    memcpy(copy,src,source_bytes);memset(fixed,0xa5,destination_bytes);memset(dynamic,0xa5,destination_bytes);
    struct prr_pre pre_a,pre_b;assert(!base30_init(&pre_a,&g,64681,0,1)&&!base30_init(&pre_b,&g,64681,0,1));
    struct x2v_hist_meta meta={.source_us=123456,.epoch_ms=234567,.frame_id=88,.generation=3,.sample_monotonic_ns=111};
    assert(!x2v_hist_packet_init(a,&g,64681,&meta)&&!x2v_hist_packet_init(b,&g,64681,&meta));
    float black_a=x2v_fused_black(&ops,&pre_a,src,a),black_b=x2v_fused_black(&ops,&pre_b,src,b);assert(!memcmp(&black_a,&black_b,sizeof black_a));
    for(int part=0;part<4;part++)x2v_fused_rows(&ops,&pre_a,src,fixed,black_a,g.height*part/4,g.height*(part+1)/4,a);
    struct shared*s=calloc(1,sizeof*s);assert(s);s->mu=(pthread_mutex_t)PTHREAD_MUTEX_INITIALIZER;s->done=(pthread_cond_t)PTHREAD_COND_INITIALIZER;
    s->pre=&pre_b;s->src=src;s->dst=dynamic;s->black=black_b;s->packet=b;s->pending=3;x2v_rows_reset(&s->schedule);
    for(unsigned i=0;i<2912;i++)atomic_init(&s->visits[i],0);
    pthread_t threads[3];struct job jobs[4];
    for(unsigned i=0;i<4;i++){jobs[i]=(struct job){s,i};if(i)assert(!pthread_create(&threads[i-1],NULL,worker,&jobs[i]));}
    run_rows(&jobs[0]);
    pthread_mutex_lock(&s->mu);assert(s->pending>=1&&!s->late_done);s->allow_late=1;pthread_cond_broadcast(&s->done);
    while(s->pending)pthread_cond_wait(&s->done,&s->mu);
    assert(s->late_done);pthread_mutex_unlock(&s->mu);
    for(unsigned i=0;i<3;i++)assert(!pthread_join(threads[i],NULL));
    unsigned rows=0,chunks=0;for(unsigned i=0;i<4;i++){rows+=s->rows[i];chunks+=s->chunks[i];}
    assert(rows==2912&&chunks==91&&s->rows[3]==0&&s->chunks[3]==0);
    for(unsigned i=0;i<2912;i++)assert(atomic_load(&s->visits[i])==1);
    assert(!memcmp(fixed,dynamic,destination_bytes));assert(!memcmp(src,copy,source_bytes));
    assert(x2v_hist_packet_complete(a)&&x2v_hist_packet_complete(b));
    assert(!memcmp(a,b,sizeof*a));
    struct tools_raw_stats stats_a,stats_b;x2v_hist_reduce(a,&stats_a);x2v_hist_reduce(b,&stats_b);assert(!memcmp(&stats_a,&stats_b,sizeof stats_a));
    base30_free(&pre_a);base30_free(&pre_b);pthread_cond_destroy(&s->done);pthread_mutex_destroy(&s->mu);
    free(s);free(src);free(copy);free(fixed);free(dynamic);free(a);free(b);
}
int main(int argc,char**argv)
{
    assert(argc==2);one_case(NULL);one_case(argv[1]);
    printf("{\"cases\":2,\"four_executors\":true,\"rows_exact_once\":2912,\"chunks\":91,\"late_zero_chunk_worker_joined\":true,\"full_frame_padding_parity\":true,\"full_hist_packet_and_stats_parity\":true,\"source_unchanged\":true,\"host_scalar_objects\":true,\"image_bytes_per_case\":23109632,\"exitcode\":0}\n");return 0;
}
