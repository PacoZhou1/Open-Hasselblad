/* QA build only. Source and encoder input, same callback, copied after all
 * workers join. No storage or IPC in the callback; no pointer escapes. */
enum { W_SIDE=160, W_HEIGHT=96, W_COUNT=6, W_TILES=9 };
struct weave_capture {
    uint32_t magic,id,ordinal,iso;
    float black,white;
    uint32_t filter,reserved;
    uint16_t sample[W_TILES][2][W_HEIGHT][W_SIDE];
};
static struct weave_capture weave_frames[W_COUNT];
static unsigned weave_n;
static void weave_probe(const uint16_t *src,const uint16_t *dst,float black,unsigned id){
    if(weave_n>=W_COUNT||nr_id_count!=3+6*weave_n||
       pre.g.x0!=16||pre.g.y0!=32||pre.g.width!=3888||pre.g.height!=2912||
       pre.g.src_stride_px!=3968||pre.g.dst_stride_px!=3968)return;
    struct weave_capture *t=&weave_frames[weave_n++];
    t->magic=0x31563258u; t->id=id; t->ordinal=nr_id_count;
    t->iso=x2v_frame_nr.iso; t->black=black; t->white=pre.white;
    t->filter=x2v_frame_nr.base; t->reserved=0;
    for(int i=0;i<W_TILES;++i){
        int x=384+(i%3)*1480;
        int y=288+(i/3)*1116;
        for(int r=0;r<W_HEIGHT;++r){
            memcpy(t->sample[i][0][r],src+3968*(32+y+r)+16+x,W_SIDE*2);
            memcpy(t->sample[i][1][r],dst+3968*(y+r)+x,W_SIDE*2);
        }
    }
}
_Static_assert(sizeof(weave_frames)<3500000,"bounded QA capture");
static void write_file(const char *path,const void *p,size_t n);
