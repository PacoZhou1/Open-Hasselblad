/* Scalar evidence only. One producer per array, reset/save by the clip owner
 * outside recording. No additional locks or file operations during capture. */
#define GQ_N 4096u
#define GQ_W 1024u
#define GQ_SLOW_NS 8000000ull
struct gq_submit {
    uint64_t acquired_ns;
    uint32_t callback_index, waits;
};
struct gq_harvest {
    uint64_t got_ns;
    uint32_t ring_wait_us, copy_us, release_us, backlog_bytes, size, wait_flags;
};
struct gq_write {
    uint64_t start_ns,end_ns;
    uint32_t size,backlog_bytes;
};
struct gq_header {
    uint64_t magic,clip_begin_ns;
    uint32_t pid,clip,ring_bytes,frames,rows,slow_writes,disk_rows,slow_ns;
};
_Static_assert(sizeof(struct gq_header)==48 && sizeof(struct gq_submit)==16 &&
               sizeof(struct gq_harvest)==32 && sizeof(struct gq_write)==24,"g50q ABI");
static struct gq_submit gq_s[GQ_N];
static struct gq_harvest gq_h[GQ_N];
static struct gq_write gq_w[GQ_W];
static uint32_t gq_disk_count;
static _Atomic unsigned gq_disabled;
static struct gq_submit *gq_current; /* submission thread only */

static inline void gq_begin(void) {
    if(atomic_load(&gq_disabled))return;
    gq_disk_count=0;
}
static inline void gq_select(uint64_t pts) {
    uint64_t id=pts/1000;
    gq_current=NULL;
    if(id>=GQ_N || atomic_load(&gq_disabled))return;
    gq_current=&gq_s[id];
    *gq_current=(struct gq_submit){0,g50_submission?
        (uint32_t)(g50_submission-g50_clocks):UINT32_MAX,0};
}
__attribute__((visibility("hidden"))) void gq_blocked(void) {
    if(gq_current)gq_current->waits++;
}
__attribute__((visibility("hidden"))) void gq_acquired(void) {
    if(gq_current)gq_current->acquired_ns=now_ns();
}
static inline struct gq_harvest *gq_get(uint64_t pts,uint64_t ns) {
    uint64_t id=pts/1000;
    if(id>=GQ_N || atomic_load(&gq_disabled))return NULL;
    struct gq_harvest *row=gq_h+id;
    *row=(struct gq_harvest){.got_ns=ns};
    return row;
}
static inline void gq_disk(uint64_t start,uint64_t stop,uint32_t bytes,uint32_t queued) {
    if(stop-start<GQ_SLOW_NS || atomic_load(&gq_disabled))return;
    uint32_t i=gq_disk_count++;
    if(i<GQ_W)gq_w[i]=(struct gq_write){start,stop,bytes,queued};
}
static int gq_save(unsigned failed,uint64_t start,uint32_t clip,uint32_t frames,uint32_t ring) {
    /* On an exceptional drain do not inspect or reuse incomplete producer
     * arrays, even on a later clip in the same process. Reject stale files by
     * checking header identity against the original frame receipt on host. */
    if(failed)atomic_store(&gq_disabled,1);
    if(atomic_load(&gq_disabled))return -1;
    uint32_t n=frames<GQ_N?frames:GQ_N,w=gq_disk_count<GQ_W?gq_disk_count:GQ_W;
    const struct gq_header header={0x3130513035473258ull,start,(uint32_t)getpid(),
        clip,ring,frames,n,gq_disk_count,w,GQ_SLOW_NS};
    const char *tmp=LIVE_DIR "/g50q.tmp", *dest=LIVE_DIR "/g50q.bin";
    FILE *f=fopen(tmp,"wb");
    if(!f)return -1;
    int ok=fwrite(&header,sizeof header,1,f)==1 &&
           fwrite(gq_s,sizeof *gq_s,n,f)==n &&
           fwrite(gq_h,sizeof *gq_h,n,f)==n &&
           fwrite(gq_w,sizeof *gq_w,w,f)==w;
    if(fclose(f) || !ok || rename(tmp,dest)){unlinkat(AT_FDCWD,tmp,0);return -1;}
    return 0;
}
