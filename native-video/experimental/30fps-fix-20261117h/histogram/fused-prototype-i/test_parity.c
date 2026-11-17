#define _DEFAULT_SOURCE
#include "fused_hist.h"
#include "stats_layout.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
#define DECL(F) \
 int base##F##_init(struct prr_pre*,const struct prr_pre_geom*,float,float,int); \
 void base##F##_free(struct prr_pre*); \
 float base##F##_black(struct prr_pre*,const uint16_t*); \
 void base##F##_rows(const struct prr_pre*,const uint16_t*,uint16_t*,float,int,int);
DECL(24) DECL(25) DECL(30)
void x2v_hist_reference(struct tools_raw_stats*,const uint16_t*,const struct prr_pre_geom*,float,int);
static struct {int fps;int(*init)(struct prr_pre*,const struct prr_pre_geom*,float,float,int);void(*free)(struct prr_pre*);struct x2v_pre_ops ops;} variants[]={
 {24,base24_init,base24_free,{base24_black,base24_rows,0}},{25,base25_init,base25_free,{base25_black,base25_rows,0}},{30,base30_init,base30_free,{base30_black,base30_rows,1}}};
static unsigned failures,cases;
static int check(int ok,const char*what,int fps,const char*fixture){if(!ok){fprintf(stderr,"FAIL fps=%d fixture=%s %s\n",fps,fixture,what);failures++;}return ok;}
struct job{const struct x2v_pre_ops*ops;struct prr_pre*pre;const uint16_t*src;uint16_t*dst;float black;int first,last;struct x2v_hist_packet*packet;};
static void*rows(void*v){struct job*j=v;x2v_fused_rows(j->ops,j->pre,j->src,j->dst,j->black,j->first,j->last,j->packet);return NULL;}
static void fill(uint16_t*raw,const struct prr_pre_geom*g,int kind){
 size_t n=(size_t)g->src_stride_px*g->src_rows;
 for(size_t i=0;i<n;i++){
  uint32_t x=(uint32_t)(i*1664525u+1013904223u);
  switch(kind){case 0:raw[i]=0;break;case 1:raw[i]=65535;break;case 2:raw[i]=(uint16_t)(x&65520);break;case 3:raw[i]=(uint16_t)(x&65532);break;case 4:raw[i]=(uint16_t)x;break;case 5:{const uint16_t v[]={0,1,15,16,511,512,1023,1024,64671,64672,64680,64681,64687,64688,65534,65535};raw[i]=v[i%16];break;}default:raw[i]=(uint16_t)(i%65536);break;}
 }
 if(kind!=0)for(int y=g->ob_y0;y<g->ob_y1;y++)for(int r=0;r<2;r++)for(int x=g->ob_x[r][0];x<g->ob_x[r][1];x++)raw[(size_t)y*g->src_stride_px+x]=(uint16_t)(1024+((x+y)%40)*16+(kind==4?7:0));
 if(kind==6)for(int y=1;y<g->src_rows;y+=6)for(int x=0;x<g->src_stride_px;x++)raw[(size_t)y*g->src_stride_px+x]=(uint16_t)((x&1)?65535:0);
}
static struct x2v_pre_ops spy_ops;static unsigned spy_b,spy_r;
static float spy_black(struct prr_pre*p,const uint16_t*s){spy_b++;return spy_ops.black(p,s);}
static void spy_rows(const struct prr_pre*p,const uint16_t*s,uint16_t*d,float b,int f,int l){spy_r++;spy_ops.rows(p,s,d,b,f,l);}
static void run_case(unsigned vi,const char*name,int pattern,const char*file,int odd,int cutsplit){
 struct prr_pre_geom g=PRR_PRE_GEOM_MODE21;if(odd){g.x0=17;g.y0=31;}
 size_t src_bytes=(size_t)g.src_stride_px*g.src_rows*2,dst_bytes=(size_t)g.dst_stride_px*g.height*2;
 uint16_t*src=malloc(src_bytes),*source_copy=malloc(src_bytes),*ref=malloc(dst_bytes),*out=malloc(dst_bytes),*off=malloc(dst_bytes);struct x2v_hist_packet*packet=malloc(sizeof*packet);
 if(!src||!source_copy||!ref||!out||!off||!packet)exit(3);
 if(file){FILE*f=fopen(file,"rb");if(!f||fread(src,1,src_bytes,f)!=src_bytes){fprintf(stderr,"bad real RAW %s\n",file);exit(4);}int extra=fgetc(f);fclose(f);if(extra!=EOF)exit(5);}else fill(src,&g,pattern);
 memcpy(source_copy,src,src_bytes);memset(ref,0xa5,dst_bytes);memset(out,0xa5,dst_bytes);memset(off,0xa5,dst_bytes);
 struct prr_pre a,b,c;const struct x2v_pre_ops*ops=&variants[vi].ops;int fps=variants[vi].fps;
 if(variants[vi].init(&a,&g,64681,0,1)||variants[vi].init(&b,&g,64681,0,1)||variants[vi].init(&c,&g,64681,0,1))exit(6);
 struct x2v_hist_meta meta={.source_us=123456,.epoch_ms=100000,.frame_id=88,.generation=7,.sample_monotonic_ns=42};check(!x2v_hist_packet_init(packet,&g,64681,&meta),"packet init",fps,name);
 float ba=ops->black(&a,src),bb=x2v_fused_black(ops,&b,src,packet);
 check(!memcmp(&ba,&bb,sizeof ba),"production black bits",fps,name);check(!memcmp(a.hist,b.hist,4096*4),"production OB histogram",fps,name);
 int cuts[5]={0,g.height/4,g.height/2,g.height*3/4,g.height};if(cutsplit){cuts[1]=1;cuts[2]=33;cuts[3]=1457;}
 struct job j[4];pthread_t workers[4];
 for(int k=0;k<4;k++){ops->rows(&a,src,ref,ba,cuts[k],cuts[k+1]);j[k]=(struct job){ops,&b,src,out,bb,cuts[k],cuts[k+1],packet};if(pthread_create(&workers[k],NULL,rows,&j[k]))exit(7);}
 for(int k=0;k<4;k++)pthread_join(workers[k],NULL);
 check(!memcmp(ref,out,dst_bytes),"entire output + padding byte parity",fps,name);check(x2v_hist_packet_complete(packet),"all sample rows complete",fps,name);check(packet->nob==7752&&packet->columns*packet->cell_rows*4==44408,"exact counts",fps,name);
 struct tools_raw_stats expected,actual;x2v_hist_reference(&expected,src,&g,64681,ops->class_all);x2v_hist_reduce(packet,&actual);check(!memcmp(&expected,&actual,sizeof actual),"full stats struct parity",fps,name);
 spy_ops=*ops;spy_b=spy_r=0;struct x2v_pre_ops spied={spy_black,spy_rows,ops->class_all};float bc=x2v_fused_black(&spied,&c,src,NULL);for(int k=0;k<4;k++)x2v_fused_rows(&spied,&c,src,off,bc,cuts[k],cuts[k+1],NULL);
 check(spy_b==1&&spy_r==4,"off directly invokes original functions",fps,name);check(!memcmp(ref,off,dst_bytes),"off full-frame parity",fps,name);check(!memcmp(src,source_copy,src_bytes),"source untouched",fps,name);
 variants[vi].free(&a);variants[vi].free(&b);variants[vi].free(&c);free(packet);free(src);free(source_copy);free(ref);free(out);free(off);cases++;
}
int main(int argc,char**argv){
 const char*names[]={"dark","saturated","12bit_shift4","14bit_shift2","16bit_codes","clip_boundaries","PD_outliers"};
 for(unsigned v=0;v<3;v++){
  for(int k=0;k<7;k++)run_case(v,names[k],k,NULL,0,k==5);
  run_case(v,"odd_origin_partition_pair_split",5,NULL,1,1);
  for(int f=1;f<argc;f++)run_case(v,argv[f],0,argv[f],0,f&1);
 }
#ifdef X2V_FORCE_SCALAR
 const char*mode="scalar C with vectorization disabled";
#else
 const char*mode="host arm64 NEON intrinsic branch";
#endif
 printf("{\"mode\":\"%s\",\"cases\":%u,\"failures\":%u,\"image_and_padding_bytes_per_case\":%u,\"grid_count\":44408,\"ob_count\":7752,\"stats_bytes\":%zu,\"four_actual_pool_threads\":true,\"real_inputs_per_profile\":%d}\n",mode,cases,failures,3968u*2912u*2u,sizeof(struct tools_raw_stats),argc-1);return failures?1:0;
}
