#include "fused_hist.h"
#include "stats_layout.h"
#include <string.h>
#include <math.h>
int x2v_hist_packet_init(struct x2v_hist_packet*p,const struct prr_pre_geom*g,float white,const struct x2v_hist_meta*meta){
 if(!p||!g||!meta||g->width<2||g->width>3888||g->height<2||g->height>2912||g->x0<0||g->y0<2||g->src_rows<1||g->src_rows>2946||g->src_stride_px<1||g->src_stride_px>3968||g->x0+g->width>g->src_stride_px||g->y0+g->height>g->src_rows||g->ob_y0<0||g->ob_y1<g->ob_y0||g->ob_y1>g->src_rows||(!isfinite(white)||white<0||white>65535))return -1;
 unsigned columns=(unsigned)(g->width+30)/32,rows=(unsigned)(g->height+30)/32,obcols=0;
 for(int r=0;r<2;r++){if(g->ob_x[r][0]<0||g->ob_x[r][1]<g->ob_x[r][0]||g->ob_x[r][1]>g->src_stride_px)return -1;obcols+=(unsigned)(g->ob_x[r][1]-g->ob_x[r][0]);}
 unsigned obrows=(unsigned)(g->ob_y1-g->ob_y0+8)/9;
 if(columns>122||rows>91||obcols>24||obrows>323||obcols*obrows>X2V_HIST_OB)return -1;
 p->columns=columns;p->cell_rows=rows;p->expected_ob=obcols*obrows;p->nob=0;atomic_init(&p->invalid,0);p->geometry=*g;p->white=white;p->meta=*meta;memset(p->rows,0,sizeof p->rows);return 0;
}
int x2v_hist_packet_matches(const struct x2v_hist_packet*p,const struct prr_pre_geom*g){return !memcmp(&p->geometry,g,sizeof*g);}
int x2v_hist_validate_pre(struct x2v_hist_packet*p,const struct prr_pre*pre){
 if(!p)return 0;
 if(!x2v_hist_packet_matches(p,&pre->g)||pre->class_first<0||pre->white!=p->white){atomic_store(&p->invalid,1);return 0;}
 return !atomic_load(&p->invalid);
}
int x2v_hist_packet_complete(const struct x2v_hist_packet*p){if(!p||p->invalid||p->nob!=p->expected_ob)return 0;for(unsigned i=0;i<p->cell_rows*2;i++)if(!p->rows[i])return 0;return 1;}
void x2v_hist_reduce(const struct x2v_hist_packet*p,struct tools_raw_stats*out){
 memset(out,0,sizeof*out);uint32_t h[4096]={0};
 for(unsigned i=0;i<p->nob;i++)h[p->ob[i]>>4]++;
 uint32_t total=0,median=0;while(median<4095&&(total+=h[median])<(p->nob+1)/2)median++;
 uint64_t sum=0,samples=0;for(unsigned i=median>32?median-32:0;i<4096&&i<=median+32;i++){sum+=(uint64_t)h[i]*(i<<4);samples+=h[i];}
 out->black=samples?(float)((double)sum/samples):0;out->white=p->white;out->source_clip_code=(uint32_t)(ceilf(p->white/16.0f)*16.0f);out->high_valid=p->nob&&out->black>=512&&p->white-out->black>=1024;
 float scale=p->white>out->black?256.0f/(p->white-out->black):0;const unsigned channel[4]={0,1,1,2};
 for(unsigned i=0;i<p->columns*p->cell_rows*4;i++){unsigned c=channel[i&3];uint32_t v=p->values[i];int bin=(int)((v-out->black)*scale);bin=bin<0?0:bin>255?255:bin;out->bins[c][bin]++;out->count[c]++;out->clipped[c]+=v>=out->source_clip_code;if(v>out->maximum[c])out->maximum[c]=v;}
}
