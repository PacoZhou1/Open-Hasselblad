/* The player owns decoder lifetime. One transient worker, one immutable pair,
 * one metadata-only request for the latest paused point while a lease is out. */
#include "hdr_frame.h"
struct still_job {
    struct prr_dec dec;
    struct prr_dec_meta meta;
    char source[256];
    unsigned epoch,index,serial,generation,repairs;
};
static struct {
    const char *path;
    pthread_mutex_t mu;
    pthread_cond_t release;
    _Atomic unsigned epoch,ready;
    unsigned seq,offered,retained;
    int running,drawing,queued,reclaiming;
    struct still_job job;
} still;

static void still_init(const char *path) {
    if(!path||!*path||still.path)return;
#ifdef X2V_ANDROID
    if(strcmp(path,"/tmp/x2v-prr-hdr"))return;
#endif
    if(mkdir(path,0700)||rmdir(path))return;
    if(pthread_mutex_init(&still.mu,NULL))return;
    if(pthread_cond_init(&still.release,NULL)){pthread_mutex_destroy(&still.mu);return;}
    atomic_init(&still.epoch,0);atomic_init(&still.ready,0);
    still.path=path;
}
static unsigned still_offer(void){
    pthread_mutex_lock(&still.mu);
    unsigned n=atomic_load(&still.ready);
    if(n)still.offered=n;
    pthread_mutex_unlock(&still.mu);
    return n;
}
static void still_drop(unsigned n){
    if(!n)return;
    char file[384];
    const char *kind[]={"ready","base","gain"};
    for(unsigned i=0;i<3;i++){
        snprintf(file,sizeof file,"%s/%s-%u.%s",still.path,kind[i],n,i?"ppm":"json");
        (void)unlink(file);
    }
    (void)rmdir(still.path);
}

static void *still_work(void *arg);
/* Called only with the owner mutex held. Never start a second writer, even
 * while a late ACK is deleting the previous payload. */
static void still_kick(void) {
    if(still.running || !still.queued || still.retained || still.reclaiming)return;
    pthread_t t;
    still.running=1;
    if(pthread_create(&t,NULL,still_work,NULL))still.queued=still.running=0;
    else (void)pthread_detach(t);
}

static void still_retire(int force) {
    if(!still.path)return;
    pthread_mutex_lock(&still.mu);
    atomic_fetch_add(&still.epoch,1);
    atomic_store(&still.ready,0);
    still.queued=0;
    while(still.drawing)pthread_cond_wait(&still.release,&still.mu);
    unsigned n=still.retained;
    if(!force && n==still.offered)n=0;
    if(n){still.retained=0;still.offered=0;}
    pthread_mutex_unlock(&still.mu);
    /* On resume and stop the consumer is withdrawn; never pin temporary
     * space on a missing GUI ACK. A late ACK cannot touch a higher serial. */
    if(n)still_drop(n);
}
static void still_ack(const char *text) {
    if(!still.path || !*text)return;
    unsigned n=0;
    for(const char *p=text;*p;++p){
        if(*p<'0'||*p>'9'||n>214748364u)return;
        n=n*10u+(unsigned)(*p-'0');
    }
    if(!n||n>2147483647u)return;
    pthread_mutex_lock(&still.mu);
    if(still.retained!=n || still.offered!=n){pthread_mutex_unlock(&still.mu);return;}
    still.retained=still.offered=0;
    atomic_store(&still.ready,0);
    still.reclaiming=1;
    pthread_mutex_unlock(&still.mu);
    still_drop(n);
    pthread_mutex_lock(&still.mu);
    still.reclaiming=0;
    still_kick();
    pthread_mutex_unlock(&still.mu);
}
static void *still_work(void *arg) {
    (void)arg;
    for(;;){
        pthread_mutex_lock(&still.mu);
        if(!still.queued || still.retained || still.reclaiming){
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
        int ok=!hdr_render(&j.dec,&j.meta,display_map.sites,display_map.count,
                           f,j.repairs,&still.epoch,j.epoch);
        pthread_mutex_lock(&still.mu);
        still.drawing=0;
        pthread_cond_broadcast(&still.release);
        ok=ok && atomic_load(&still.epoch)==j.epoch;
        pthread_mutex_unlock(&still.mu);
        int saved=ok&&!hdr_publish(still.path,j.serial,j.index,f,j.source,j.generation);
        free(f);
        if(!saved)continue;
        pthread_mutex_lock(&still.mu);
        int keep=atomic_load(&still.epoch)==j.epoch;
        if(keep){
            still.retained=j.serial;
            atomic_store(&still.ready,j.serial);
        }
        pthread_mutex_unlock(&still.mu);
        if(!keep)still_drop(j.serial);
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
    if(still.seq<2147483647u) {
        still.job=(struct still_job){.dec=p->dec,.meta=p->rendering_meta,
            .epoch=atomic_load(&still.epoch),.serial=++still.seq,
            .index=(unsigned)p->index,.generation=(unsigned)p->generation,.repairs=p->repaired};
        memcpy(still.job.source,p->source,len+1);
        still.queued=1;
        still_kick();
    }
    pthread_mutex_unlock(&still.mu);
}
