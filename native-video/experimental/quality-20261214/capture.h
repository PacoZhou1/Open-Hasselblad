/* Host diagnostic only. Fixed mosaic tile, after NR, before OEM DPC; no Bayer
 * samples in the public package. No callbacks to AE and no hot-path I/O. */
#ifndef X2V_CAPTURE14
#define X2V_CAPTURE14
enum { N_SIDE=128, N_FRAMES=10 };
struct x2v_nr_sample {
    uint32_t id,iso,black,gate,cap;
    uint16_t input[N_SIDE][N_SIDE],output[N_SIDE][N_SIDE];
};
static struct x2v_nr_sample x2v_test_raw[N_FRAMES];
static unsigned x2v_nobs;
static void x2v_collect(const uint16_t *s,const uint16_t *d,uint32_t id,float black,int all) {
    if(x2v_nobs>=N_FRAMES)return;
    struct x2v_nr_sample *f=x2v_test_raw+x2v_nobs++;
    f->id=id; f->iso=x2v_frame_nr.iso; f->black=(unsigned)(black+.5f);
    f->gate=x2v_frame_nr.base;f->cap=x2v_frame_nr.limit;
    double g=floor(65279.*32768./((double)pre.white-black)+.5);
    if(g>65535)g=65535;
    double v=floor(black*g+.5)-(double)(256<<15);
    unsigned bias=v>0?(unsigned)v:0;
    for(unsigned y=0;y<N_SIDE;y++){
        int row=1392+(int)y;
        const uint16_t *p=s+3968*(32+row)+16+1880;
        memcpy(f->output[y],d+3968*row+1880,N_SIDE*2);
        for(int x=0;x<N_SIDE;x++){
            unsigned c=row%6==5 && (all || (x&1))?
                ((unsigned)p[x-7936]+p[x+7936]+1)/2 : p[x];
            unsigned q=c*(unsigned)g;
            f->input[y][x]=x2v_nr_u(q>bias?(q-bias+16384u)>>15:0,65535u);
        }
    }
}
static void x2v_save_quality(void){
    if(!x2v_nobs)return;
    FILE *f=fopen(LIVE_DIR "/quality.bin","wb");
    if(f){fwrite(x2v_test_raw,sizeof(*x2v_test_raw),x2v_nobs,f);fclose(f);}
}
#endif
