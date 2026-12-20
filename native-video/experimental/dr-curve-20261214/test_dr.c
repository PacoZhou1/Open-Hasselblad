#ifdef NDEBUG
#undef NDEBUG
#endif
#include "dr_xmd.h"
#include <stdio.h>
#include <stdlib.h>
#include <assert.h>

enum { NSRC = 2946*3968 };
static struct dr_batch collector;
static uint16_t src[NSRC], guard[DR_WORDS+2];

static struct dr_meta meta(int i) {
    return (struct dr_meta){.frame_id=90u+(unsigned)i, .stamp_us=1000000ull+41667u*(unsigned)i,
                             .shutter_seconds=.001f,.video_iso=100,.analog_raw=2000,.digital_raw=1000};
}
static void submit(int i,struct dr_meta m) {
    dr_offer(&collector,src,sizeof src,3920,2946,7936,meta(i).frame_id,meta(i).stamp_us,&m);
}
static void xmd_check(void) {
    struct xmd_snapshot s={.frame_id=90,.state=XMD_OK,.native_timestamp=1000000,.container_permission=1};
    struct dr_meta m=meta(0),other;
    int tags[4]={0x41f,0x3ee,0x3ea,0x41d},types[4]={5,4,6,5};
    void *values[4]={&m.digital_raw,&m.video_iso,&m.shutter_seconds,&m.analog_raw};
    for (int i=0;i<4;i++) {
        struct xmd_field *f=&s.fields[i];
        f->tag=tags[i];f->state=XMD_COPIED;f->native_type=types[i];
        f->native_count=1;f->copied_bytes=4;
        memcpy(f->data,values[i],4);
    }
    assert(!dr_meta_from_xmd(&s,&other) && !memcmp(&m,&other,sizeof m));
    s.observed_writer_count=1;
    assert(dr_meta_from_xmd(&s,&other));
    s.observed_writer_count=0;s.fields[2].native_type=4;
    assert(dr_meta_from_xmd(&s,&other));
    s.fields[2].native_type=6;s.fields[3].state=XMD_ABSENT;
    assert(dr_meta_from_xmd(&s,&other));
}
int main(void) {
    xmd_check();
    for (unsigned i=0;i<NSRC;i++) src[i]=(uint16_t)(i*16u);
    guard[0]=23;guard[DR_WORDS+1]=4;
    assert(!x2v_dr_center(guard+1,DR_WORDS,src,sizeof src,3920,2946,7936));
    assert(guard[0]==23 && guard[DR_WORDS+1]==4);
    for (int i=0;i<DR_WORDS;i++)
        assert(guard[i+1]==src[(i/DR_N+1392)*3968+1864+i%DR_N]);
    assert(x2v_dr_center(guard,DR_WORDS-1,src,sizeof src,3920,2946,7936));
    assert(x2v_dr_center(guard,DR_WORDS,src,sizeof src-2,3920,2946,7936));
    assert(x2v_dr_center(guard,DR_WORDS,src,sizeof src,3920,2946,7840));
    assert(x2v_dr_center(src,DR_WORDS,src,sizeof src,3920,2946,7936));
    assert(x2v_dr_center(src+5,DR_WORDS,src,sizeof src,3920,2946,7936));
    assert(x2v_dr_center(src+NSRC-2,DR_WORDS,src,sizeof src,3920,2946,7936));
    submit(0,meta(0));
    assert(collector.n==0 && !dr_take(&collector));
    assert(!dr_arm(&collector) && dr_arm(&collector));
    submit(0,meta(0));
    struct dr_meta wrong=meta(1);wrong.analog_raw++;
    submit(1,wrong);
    assert(collector.state==DR_REJECTED && !dr_take(&collector));
    assert(!dr_cancel(&collector) && !dr_arm(&collector));
    submit(0,meta(1));
    assert(collector.state==DR_REJECTED && !dr_take(&collector));
    assert(!dr_cancel(&collector) && !dr_arm(&collector));
    for (int i=0;i<8;i++) {
        src[1392*3968+1864]=(uint16_t)(16*i);
        submit(i,meta(i));
    }
    submit(8,meta(8));
    assert(collector.n==8 && collector.state==DR_READY);
    const struct dr_sample *p=dr_take(&collector);
    assert(p && dr_cancel(&collector) && dr_arm(&collector) && !dr_take(&collector));
    for (int i=0;i<8;i++) {
        assert(p[i].raw[0]==16*i && p[i].m.frame_id==90u+(unsigned)i);
        assert(p[i].raw[DR_WORDS-1]==guard[DR_WORDS]);
    }
    assert(fwrite(p,sizeof *p,8,stdout)==8);
    assert(!dr_release(&collector) && dr_release(&collector) && !dr_arm(&collector));
    assert(!dr_cancel(&collector));
    return 0;
}
