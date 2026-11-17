#include "fused_hist.h"
#include "stats_layout.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
int base30_init(struct prr_pre*,const struct prr_pre_geom*,float,float,int);void base30_free(struct prr_pre*);float base30_black(struct prr_pre*,const uint16_t*);void base30_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int);
static unsigned checks,failures;
#define C(x) do{checks++;if(!(x)){failures++;fprintf(stderr,"FAIL boundary line%d\n",__LINE__);}}while(0)
struct row_job {const struct x2v_pre_ops*ops;struct prr_pre*pre;const uint16_t*src;uint16_t*dst;float black;int first,last;struct x2v_hist_packet*packet;};
static void*row_job(void*arg){struct row_job*j=arg;x2v_fused_rows(j->ops,j->pre,j->src,j->dst,j->black,j->first,j->last,j->packet);return NULL;}
int main(void){struct prr_pre_geom g=PRR_PRE_GEOM_MODE21,bad;struct x2v_hist_meta meta={0};struct x2v_hist_packet*p=malloc(sizeof*p);C(p!=NULL);
 bad=g;bad.width=4000;C(x2v_hist_packet_init(p,&bad,64681,&meta)!=0);bad=g;bad.height=2913;C(x2v_hist_packet_init(p,&bad,64681,&meta)!=0);bad=g;bad.src_stride_px=4096;C(x2v_hist_packet_init(p,&bad,64681,&meta)!=0);bad=g;bad.ob_x[0][1]=99999;C(x2v_hist_packet_init(p,&bad,64681,&meta)!=0);C(x2v_hist_packet_init(p,&g,NAN,&meta)!=0);C(x2v_hist_packet_init(p,&g,-1,&meta)!=0);C(x2v_hist_packet_init(p,&g,65536,&meta)!=0);
 C(!x2v_hist_packet_init(p,&g,64681,&meta));C(!x2v_hist_packet_complete(p));
 size_t bytes=(size_t)g.src_stride_px*g.src_rows*2,outbytes=(size_t)g.dst_stride_px*g.height*2;uint16_t*raw=malloc(bytes),*a=malloc(outbytes),*b=malloc(outbytes);if(!raw||!a||!b)return 3;for(size_t i=0;i<bytes/2;i++)raw[i]=(uint16_t)(i&65520);
 struct prr_pre pre;C(!base30_init(&pre,&g,64681,0,1));struct x2v_pre_ops ops={base30_black,base30_rows,1};float black=x2v_fused_black(&ops,&pre,raw,p);C(p->nob==7752);float again=x2v_fused_black(&ops,&pre,raw,p);C(!memcmp(&black,&again,4));C(p->invalid&&p->nob==7752);C(!x2v_hist_packet_complete(p));base30_free(&pre);
 C(!base30_init(&pre,&g,64681,0,0));C(!x2v_hist_packet_init(p,&g,64681,&meta));black=x2v_fused_black(&ops,&pre,raw,p);memset(a,0xa5,outbytes);memset(b,0xa5,outbytes);base30_rows(&pre,raw,a,black,0,g.height);x2v_fused_rows(&ops,&pre,raw,b,black,0,g.height,p);C(!memcmp(a,b,outbytes));C(p->invalid&&!x2v_hist_packet_complete(p));base30_free(&pre);
 C(!base30_init(&pre,&g,64681,0,1));C(!x2v_hist_packet_init(p,&g,64680,&meta));black=x2v_fused_black(&ops,&pre,raw,p);base30_rows(&pre,raw,a,black,0,g.height);
 struct row_job jobs[4];pthread_t threads[4];for(int i=0;i<4;i++){jobs[i]=(struct row_job){&ops,&pre,raw,b,black,g.height*i/4,g.height*(i+1)/4,p};if(pthread_create(&threads[i],NULL,row_job,&jobs[i]))return 4;}for(int i=0;i<4;i++)pthread_join(threads[i],NULL);
 C(!memcmp(a,b,outbytes));C(p->invalid&&!x2v_hist_packet_complete(p));base30_free(&pre);
 free(p);free(raw);free(a);free(b);printf("{\"checks\":%u,\"failures\":%u,\"bad_input_rejects_optional_stats_only\":true,\"double_black_bounded\":true,\"disabled_class_fix_and_white_mismatch_preserve_image\":true}\n",checks,failures);return failures?1:0;}
