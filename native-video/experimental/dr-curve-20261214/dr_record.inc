/* Optional diagnostic build only. The verified host must check the exact
 * firmware XMD ABI/lease BEFORE enabling this isolated recorder process. */
#if defined(X2V_BENCH_DR) && X2V_BENCH_DR == 1
#include "dr_record.h"
#include "metadata_binding.h"
static struct dr_record dr_clip;
static int dr_bind_status=-1;

static void dr_on_start(void)
{
    int saved=errno;
    const char *armed=getenv("X2V_BENCH_DR");
    if (armed && !strcmp(armed,"pinned-xmd1-readonly-v1")) {
        if (dr_bind_status==-1) dr_bind_status=xmd_bind_getter();
        int rc=dr_bind_status ? dr_bind_status :
            dr_record_begin(&dr_clip,atomic_load(&S.clip),DR_FPS,DR_MODE,xmd_sample_pinned_frame);
        fprintf(stderr,"X2V_DR clip=%u armed=%d rc=%d\n",atomic_load(&S.clip),!rc,rc);
    }
    errno=saved;
}
static int dr_save(int fd,const void *data,size_t size)
{
    const unsigned char *pos=data;
    while (size) {
        ssize_t put=write(fd,pos,size);
        if (put<=0) return -1;
        size-=(size_t)put;
        pos+=(size_t)put;
    }
    return 0;
}
static void dr_on_end(unsigned written,int error)
{
    if (!dr_clip.active) return;
    int saved=errno;
    unsigned clip=atomic_load(&S.clip);
    const struct dr_sample *rows=dr_record_end(&dr_clip,clip,written,atomic_load(&S.copied),
        atomic_load(&S.lost),atomic_load(&S.dropped),error);
    int ok=0;
    if (rows) {
        char dest[160];
        int n=snprintf(dest,sizeof dest,LIVE_DIR "/dr-%u-%u.xdr",(unsigned)getpid(),clip);
        if (n>0 && n<(int)sizeof dest) {
            int fd=open(dest,O_WRONLY|O_CREAT|O_CLOEXEC|O_EXCL,0600);
            if (fd>=0) {
                int io=dr_save(fd,rows,sizeof dr_clip.batch.samples) ||
                       dr_save(fd,&dr_clip.trailer,sizeof dr_clip.trailer);
                if (!close(fd) && !io) ok=1;
                else (void)unlink(dest);
            }
        }
        (void)dr_release(&dr_clip.batch);
    }
    fprintf(stderr,"X2V_DR pid=%u clip=%u samples=%u valid_file=%d\n",
            (unsigned)getpid(),clip,dr_clip.batch.n,ok);
    errno=saved;
}
#endif
