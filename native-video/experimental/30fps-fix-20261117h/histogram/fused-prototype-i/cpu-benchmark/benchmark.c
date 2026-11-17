#define _DEFAULT_SOURCE
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <time.h>
#include <signal.h>
#include <sys/resource.h>
#include <unistd.h>
#include "prr_pre.h"
#include "tools_raw_stats.h"
#include "fused_hist.h"
int base30_init(struct prr_pre*,const struct prr_pre_geom*,float,float,int);void base30_free(struct prr_pre*);float base30_black(struct prr_pre*,const uint16_t*);void base30_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int);
#define N 4
static uint16_t raw[3968*2946],reference[3968*2912],observed[3968*2912];
static struct x2v_hist_packet packet;
static int clock_valid=1;
static uint64_t clock_ns(clockid_t id){struct timespec t;if(clock_gettime(id,&t)){clock_valid=0;return 0;}return(uint64_t)t.tv_sec*1000000000+t.tv_nsec;}
static void alarm_handler(int sig){(void)sig;const char s[]="{\"error\":\"alarm_budget\",\"SDK_calls\":false}\n";write(1,s,sizeof s-1);_exit(124);}
static int metric(char*out,size_t room,const char*key,const double*x,unsigned n){double sum=0,max=0;for(unsigned i=0;i<n;i++){sum+=x[i];if(x[i]>max)max=x[i];}return snprintf(out,room,"\"%s\":{\"mean_ms\":%.6f,\"max_ms\":%.6f}",key,n?sum/n:0,max);}
int main(int argc,char**argv,char**envp){(void)argc;(void)argv;(void)envp;signal(SIGALRM,alarm_handler);alarm(3);
 struct rlimit core={0,0},cpu={2,3},as={96u<<20,96u<<20},file={4096,4096};
 if(setrlimit(RLIMIT_CORE,&core)||setrlimit(RLIMIT_CPU,&cpu)||setrlimit(RLIMIT_AS,&as)||setrlimit(RLIMIT_FSIZE,&file)){const char s[]="{\"error\":\"limits\"}\n";write(1,s,sizeof s-1);return 2;}
 uint64_t start=clock_ns(CLOCK_MONOTONIC),deadline=start+2000000000ull;struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;
 for(size_t i=0;i<sizeof raw/2;i++)raw[i]=(uint16_t)((i*69069u)&65520);
 for(int y=g.ob_y0;y<g.ob_y1;y++)for(int r=0;r<2;r++)for(int x=g.ob_x[r][0];x<g.ob_x[r][1];x++)raw[(size_t)y*g.src_stride_px+x]=(uint16_t)(1024+((x+y)%40)*16);
 memset(reference,0xa5,sizeof reference);memset(observed,0xa5,sizeof observed);
 struct prr_pre original_pre,sampled_pre;if(base30_init(&original_pre,&g,64681,0,1)||base30_init(&sampled_pre,&g,64681,0,1))return 3;
 struct x2v_pre_ops ops={base30_black,base30_rows,1};struct tools_raw_stats old_stats,new_stats;unsigned n=0;int parity=1;
 double base_wall[N],base_cpu[N],fused_wall[N],fused_cpu[N],reduce_wall[N],reduce_cpu[N];float old_black=0,new_black=0;
 for(unsigned i=0;i<N&&clock_ns(CLOCK_MONOTONIC)<deadline;i++){
  for(unsigned turn=0;turn<2;turn++){
   int fused=((i+turn)&1)!=0;uint64_t w=clock_ns(CLOCK_MONOTONIC),c=clock_ns(CLOCK_THREAD_CPUTIME_ID);
   if(!fused){
    tools_raw_collect(&old_stats,raw,&g,64681,1);old_black=base30_black(&original_pre,raw);
    for(int part=0;part<4;part++)base30_rows(&original_pre,raw,reference,old_black,g.height*part/4,g.height*(part+1)/4);
    base_cpu[i]=(clock_ns(CLOCK_THREAD_CPUTIME_ID)-c)/1e6;base_wall[i]=(clock_ns(CLOCK_MONOTONIC)-w)/1e6;
   }else{
    struct x2v_hist_meta meta={.source_us=1000+i,.epoch_ms=100000,.frame_id=i,.sample_monotonic_ns=w};
    if(x2v_hist_packet_init(&packet,&g,64681,&meta))return 4;
    new_black=x2v_fused_black(&ops,&sampled_pre,raw,&packet);
    for(int part=0;part<4;part++)x2v_fused_rows(&ops,&sampled_pre,raw,observed,new_black,g.height*part/4,g.height*(part+1)/4,&packet);
    fused_cpu[i]=(clock_ns(CLOCK_THREAD_CPUTIME_ID)-c)/1e6;fused_wall[i]=(clock_ns(CLOCK_MONOTONIC)-w)/1e6;
   }
  }
  uint64_t w=clock_ns(CLOCK_MONOTONIC),c=clock_ns(CLOCK_THREAD_CPUTIME_ID);x2v_hist_reduce(&packet,&new_stats);reduce_cpu[i]=(clock_ns(CLOCK_THREAD_CPUTIME_ID)-c)/1e6;reduce_wall[i]=(clock_ns(CLOCK_MONOTONIC)-w)/1e6;
  if(!x2v_hist_packet_complete(&packet)||memcmp(&old_black,&new_black,4)||memcmp(&old_stats,&new_stats,sizeof old_stats)||memcmp(reference,observed,sizeof observed)){parity=0;break;}n++;
 }
 base30_free(&original_pre);base30_free(&sampled_pre);
 char out[4096];int at=snprintf(out,sizeof out,"{\"scope\":\"30 class-all CPU-only complete preprocessing; single-thread four sequential row parts; cached synthetic LE16; excludes SDK/DMA/sync/GUI and real pool scheduling\",\"pairs\":%u,\"max_pairs\":4,\"usable\":%s,\"parity\":%s,\"clock_valid\":%s,\"elapsed_ms\":%.3f,\"static_raw_and_outputs_bytes\":%zu,\"packet_bytes\":%zu,\"image_and_padding_bytes_compared\":%zu,\"SDK_calls\":false,",n,n&&parity&&clock_valid?"true":"false",parity?"true":"false",clock_valid?"true":"false",(clock_ns(CLOCK_MONOTONIC)-start)/1e6,sizeof raw+sizeof reference+sizeof observed,sizeof packet,sizeof observed);
 at+=metric(out+at,sizeof out-at,"baseline_callback_wall",base_wall,n);out[at++]=',';at+=metric(out+at,sizeof out-at,"baseline_callback_cpu",base_cpu,n);out[at++]=',';
 at+=metric(out+at,sizeof out-at,"fused_callback_wall",fused_wall,n);out[at++]=',';at+=metric(out+at,sizeof out-at,"fused_callback_cpu",fused_cpu,n);out[at++]=',';
 at+=metric(out+at,sizeof out-at,"background_reduce_wall",reduce_wall,n);out[at++]=',';at+=metric(out+at,sizeof out-at,"background_reduce_cpu",reduce_cpu,n);at+=snprintf(out+at,sizeof out-at,"}\n");if(at<0||(size_t)at>=sizeof out)return 5;int ok=write(1,out,(size_t)at)==at;alarm(0);return !ok||!n||!parity||!clock_valid;
}
