/* No persistent threads. B5 first publishes its unchanged RGB; fragments of
 * this optional task never participate in the playback clock or serial. */
#include "hdr_frame.h"
struct still_job {
    struct prr_dec dec;
    struct prr_dec_meta meta;
    char source[256];
    const uint8_t *sdr;
    unsigned epoch,index,serial,generation,repairs;
};
enum { STILL_SLOTS=3 };
static struct {
    const char *path;
    pthread_mutex_t mu;
    pthread_cond_t release;
    _Atomic unsigned epoch,ready;
    unsigned seq,offered,retained[STILL_SLOTS];
    int running,drawing,queued;
    struct still_job job;
} still;

static void still_init(const char *path) {
    if (!path || !*path || still.path) return;
#ifdef X2V_ANDROID
    if (strcmp(path,"/tmp/x2v-prr-hdr")) return;
#endif
    if (pthread_mutex_init(&still.mu,NULL)) return;
    if (pthread_cond_init(&still.release,NULL)) { pthread_mutex_destroy(&still.mu); return; }
    /* This version deliberately never resumes another process's directory.
     * Existing/unwritable directory or a crash remnant means ordinary SDR. */
    if (mkdir(path,0700)) {
        pthread_cond_destroy(&still.release);
        pthread_mutex_destroy(&still.mu);
        return;
    }
    atomic_init(&still.epoch,0);
    atomic_init(&still.ready,0);
    still.path=path;
}

/* Publish invalidation before the decoder or output plane may change.
 * Wait only for a worker actually reading memory, never for filesystem I/O. */
static void still_drop(unsigned n);
static unsigned still_offer(void) {
    pthread_mutex_lock(&still.mu);
    unsigned n=atomic_load(&still.ready);
    if(n)still.offered=n;
    pthread_mutex_unlock(&still.mu);
    return n;
}
static void still_retire(void) {
    if(!still.path)return;
    pthread_mutex_lock(&still.mu);
    atomic_fetch_add(&still.epoch,1);
    unsigned forgotten=atomic_exchange(&still.ready,0);
    if(forgotten==still.offered)forgotten=0;
    if(forgotten)for(int k=0;k<STILL_SLOTS;k++)
        if(still.retained[k]==forgotten)still.retained[k]=0;
    still.queued=0;
    while(still.drawing)pthread_cond_wait(&still.release,&still.mu);
    pthread_mutex_unlock(&still.mu);
    if(forgotten)still_drop(forgotten);
}

static void still_drop(unsigned n) {
    if(!n)return;
    char file[384];
    const char *keys[]={"base","gain","sdr","ready"};
    for(unsigned k=0;k<4;k++){
        snprintf(file,sizeof file,"%s/%s-%u.%s",still.path,keys[k],n,k==3?"json":"ppm");
        (void)unlink(file);
    }
}
static void still_ack(const char *text) {
    if(!still.path || !*text)return;
    unsigned n=0;
    for(const char *p=text;*p;++p) {
        if(*p<'0'||*p>'9'||n>214748364u)return;
        n=n*10u+(unsigned)(*p-'0');
    }
    if(!n||n>2147483647u)return;
    pthread_mutex_lock(&still.mu);
    int found=0;
    for(int k=0;k<STILL_SLOTS;k++)if(still.retained[k]==n){
        still.retained[k]=0;found=1;
    }
    if (atomic_load(&still.ready)==n)atomic_store(&still.ready,0);
    pthread_mutex_unlock(&still.mu);
    if(found)still_drop(n);
}

static void *still_work(void *unused) {
    (void)unused;
    for (;;) {
        pthread_mutex_lock(&still.mu);
        if(!still.queued){
            still.running=0;
            pthread_cond_broadcast(&still.release);
            pthread_mutex_unlock(&still.mu);
            return NULL;
        }
        struct still_job j=still.job;
        still.queued=0;
        pthread_mutex_unlock(&still.mu);
        struct hdr_frame *f=calloc(1,sizeof *f);
        if(!f)continue;
        pthread_mutex_lock(&still.mu);
        if(atomic_load(&still.epoch)!=j.epoch){
            pthread_mutex_unlock(&still.mu);free(f);continue;
        }
        still.drawing=1;
        pthread_mutex_unlock(&still.mu);
        int ok=!hdr_render(&j.dec,&j.meta,display_map.sites,display_map.count,f,
                           j.sdr,j.repairs,&still.epoch,j.epoch);
        pthread_mutex_lock(&still.mu);
        still.drawing=0;
        pthread_cond_broadcast(&still.release);
        ok=ok && atomic_load(&still.epoch)==j.epoch;
        pthread_mutex_unlock(&still.mu);
        int saved=ok && !hdr_publish(still.path,j.serial,j.index,f,j.source,j.generation);
        free(f);
        /* Even a cancel that raced publication cannot make a stale result
         * eligible. The only GUI authority is hdrSerial from /state. */
        int kept=0;
        pthread_mutex_lock(&still.mu);
        if(saved && atomic_load(&still.epoch)==j.epoch){
            for(int k=0;k<STILL_SLOTS;k++)if(!still.retained[k]){
                still.retained[k]=j.serial;
                atomic_store(&still.ready,j.serial);
                kept=1;break;
            }
        }
        pthread_mutex_unlock(&still.mu);
        if(ok&&!kept)still_drop(j.serial);
    }
}
static void still_request(const struct player *p) {
    if(!still.path || (p->phase!=PH_PAUSED && p->phase!=PH_ENDED) ||
       !p->rendering_valid || !p->dec_open || !p->rgb ||
       p->out_w!=HDR_W || p->out_h!=HDR_H || p->view.scale!=4 ||
       p->generation<=0 || p->index<0 || atomic_load(&p->publish_error) ||
       atomic_load(&p->published)!=p->generation || !display_map.count ||
       (p->fps!=24 && p->fps!=25 && p->fps!=30 && p->fps!=50))return;
    const char *name=strrchr(p->source,'/');
    if(strncmp(name?name+1:p->source,"X2V_PRR_",8))return;
    size_t len=strlen(p->source);
    if(!len || len>=sizeof still.job.source)return;
    for(size_t i=0;i<len;i++){
        unsigned char c=(unsigned char)p->source[i];
        if(!(c>='0'&&c<='9') && !(c>='a'&&c<='z') && !(c>='A'&&c<='Z') &&
           c!='/'&&c!='.'&&c!='-'&&c!='_')return;
    }
    pthread_mutex_lock(&still.mu);
    int free_slot=0;
    for(int k=0;k<STILL_SLOTS;k++)if(!still.retained[k])free_slot=1;
    if(free_slot && still.seq<2147483647u) {
        still.job=(struct still_job){.dec=p->dec,.meta=p->rendering_meta,
            .sdr=p->rgb,.epoch=atomic_load(&still.epoch),.serial=++still.seq,
            .index=(unsigned)p->index,.generation=(unsigned)p->generation,.repairs=p->repaired};
        memcpy(still.job.source,p->source,len+1);
        still.queued=1;
        if(!still.running) {
            pthread_t worker;
            still.running=1;
            if(pthread_create(&worker,NULL,still_work,NULL))still.queued=still.running=0;
            else (void)pthread_detach(worker);
        }
    }
    pthread_mutex_unlock(&still.mu);
}
