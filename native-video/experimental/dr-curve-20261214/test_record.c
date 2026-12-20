/* Offline-only host harness. Metadata snapshots, borrowed source and clip
 * lifecycle are local fixtures. The real camera SDK is never linked. */
#define _POSIX_C_SOURCE 200809L
#define X2V_BENCH_DR 1
#define LIVE_DIR "."
#define DR_FPS 25
#define DR_MODE 17
#include <assert.h>
#include <fcntl.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/stat.h>
#include <stdatomic.h>
static struct { _Atomic unsigned clip, copied, lost, dropped; } S;
#include "dr_record.inc"
static int reads, fake_error, binds;
static uint16_t src[2946*3968];
struct sample { unsigned id; uint64_t ts; int fake; };
int xmd_bind_getter(void) { binds++; return 0; }
int xmd_sample_pinned_frame(const void *frame, struct xmd_snapshot *s)
{
    reads++;
    if (fake_error) return 1;
    const struct sample *input=frame;
    *s=(struct xmd_snapshot){.frame_id=input->id,.native_timestamp=input->ts,
        .container_permission=3,.state=XMD_OK};
    if (input->fake==1) s->frame_id--;
    if (input->fake==2) s->observed_writer_count=1;
    unsigned iso=input->fake==3?200:100;
    int analogue=2000, digital=1000;
    float tv=.01f;
    int black[4]={4049,4044,4044,4049};
    uint16_t bit=12;
    int tags[]={0x41f,0x3ea,0x41d,0x3ee,0x4c3,0x50c};
    int types[]={5,6,5,4,5,2};
    const void *values[]={&digital,&tv,&analogue,&iso,&black,&bit};
    for (int i=0;i<6;i++) {
        struct xmd_field *f=&s->fields[i];
        f->state=XMD_COPIED;
        f->tag=tags[i]; f->native_count=i==4?4:1; f->native_type=types[i];
        f->copied_bytes=i==4?16:i==5?2:4;
        memcpy(f->data,values[i],f->copied_bytes);
    }
    if (input->fake==4) s->fields[4].native_count=5;
    errno=EIO;
    return 0;
}
static void record(int attempt)
{
    S.clip++;
    S.copied=20; S.lost=attempt==6; S.dropped=attempt==7;
    reads=0;
    fake_error=attempt==5;
    dr_on_start();
    int off=attempt==-1;
    assert(dr_clip.active==!off);
    for (unsigned i=0;i<20;i++) {
        unsigned id=100+i;
        uint64_t ts=1000000ull+(uint64_t)i*40000;
        if (attempt==8 && i==12) ts+=7000;
        struct sample f={id,ts,(i==12)?attempt:0};
        src[1392*3968+1864]=(uint16_t)(16*i);
        errno=EINVAL;
        dr_record_frame(&dr_clip,&f,src,sizeof src,3920,2946,7936,S.clip,
                        id,ts,4056.5f,64681.f);
        assert(errno==EINVAL && src[1392*3968+1864]==16*i);
    }
    if (off) {
        assert(!reads && !binds);
        dr_on_end(20,0);
        return;
    }
    assert(reads>0 && reads<=8 && binds==1);
    dr_on_end(attempt==9?17:20,attempt==10);
    assert(!dr_clip.active && dr_clip.batch.state==DR_IDLE);
    char name[160];
    snprintf(name,sizeof name,"./dr-%u-%u.xdr",(unsigned)getpid(),atomic_load(&S.clip));
    struct stat st;
    if (attempt==0) {
        assert(reads==8 && !stat(name,&st) && (st.st_mode&0777)==0600 && st.st_size==590432);
        puts(name);
    } else assert(stat(name,&st)!=0 && errno==ENOENT);
}
int main(void)
{
    assert(!unsetenv("X2V_BENCH_DR"));
    record(-1);
    assert(!setenv("X2V_BENCH_DR","pinned-xmd1-readonly-v1",1));
    for (int i=1;i<=10;i++) record(i);
    record(0);
    return 0;
}
