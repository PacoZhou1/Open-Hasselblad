/* Included at the end of the *trial* D2 translation unit. All declarations
 * are private. No new export, hook, service, DSP graph or recording buffer. */
#include "sample.inc"
#include "wire.inc"

enum { MON_LIMIT_US=12500, MON_STALE_US=100000 };
static struct lw_ring mon_ring;
static _Atomic int mon_initialized,mon_busy,mon_exit,mon_hold;
static _Atomic uint64_t mon_permit_us,mon_cut_ms;
static _Atomic unsigned mon_offered,mon_rejected,mon_overruns,mon_cost_max,mon_no_metadata;
static pthread_t mon_thread;
static int mon_started;
static uint64_t mon_wall(void) {
    struct timespec t;
    return !clock_gettime(CLOCK_REALTIME,&t)?(uint64_t)t.tv_sec*1000+t.tv_nsec/1000000:0;
}
static uint64_t mon_uptime(void) {
#ifdef MON_TEST
    return mon_test_uptime;
#else
    struct timespec t;
    return !clock_gettime(CLOCK_BOOTTIME,&t)?(uint64_t)t.tv_sec:0;
#endif
}
static int mon_idle(void) {
    return !atomic_load(&mon_exit) && !atomic_load(&mon_hold) && isp_view &&
        !atomic_load(&released) && atomic_load(&S.state)==ST_IDLE &&
        !atomic_load(&S.recording) && atomic_load(&S.pv_seen)>=2;
}
static void mon_cut(void) {
    atomic_store(&mon_permit_us,0);
    uint64_t at=mon_wall(),old=atomic_load(&mon_cut_ms);
    if(!at)at=MON_SAFE_INTEGER;
    while(old<at && !atomic_compare_exchange_weak(&mon_cut_ms,&old,at)){}
    if(atomic_load(&mon_initialized))lw_epoch(&mon_ring,0);
}
static int mon_budget(uint64_t ticket,uint64_t until) {
    uint64_t now=now_ns()/1000;
    return now && now<until && now<atomic_load(&mon_permit_us) &&
        ticket>atomic_load(&mon_cut_ms) && atomic_load(&mon_ring.epoch)==ticket && mon_idle();
}
#include "raster.inc"
static struct mon_scratch mon_work;
static uint8_t mon_pair[mon_N*4],mon_gain_rgb[mon_N*3];
static struct mon_slots mon_out;

/* Read only the bounded, already-completed native AE cache and original
 * WB accessor. If either fails, no unit gain, scene fit or default WB. */
struct mon_meta { struct prr_camera_meta camera; float gain; };
static int mon_colour(struct mon_meta *m) {
    memset(m,0,sizeof *m);
    if(x2v_capture_camera_meta(&m->camera) || m->camera.valid!=1 ||
       x2v_preview_exposure_read(&m->gain) || !isfinite(m->gain) ||
       m->gain<=0 || m->gain>1024.f)return 0;
    int valid=0;
    float observed=preview_gain_for_frame(&valid);
    uint64_t t=atomic_load(&preview_gain_at),now=now_ns();
    return valid && t && now>=t && now-t<=150000000 && observed==m->gain;
}
static int mon_available(void) {
    if(!atomic_load(&mon_initialized) || !mon_idle() || atomic_load(&mon_busy) ||
       atomic_load(&S.in_flight)!=1)return 0;
    uint64_t epoch=atomic_load(&mon_ring.epoch);
    return epoch && mon_budget(epoch,UINT64_MAX) &&
        (atomic_load(&mon_ring.cells[0].state)==LW_FREE || atomic_load(&mon_ring.cells[1].state)==LW_FREE);
}
/* The callback owns a cell until unmap succeeds. The service's buffer address
 * is never stored in a queue. No syscalls for file I/O or waiting here. */
static struct lw_cell *mon_take(const void *frame,const uint16_t *src,size_t bytes,uint64_t entered) {
    if (!entered || !mon_available() || atomic_exchange(&mon_busy,1))return NULL;
    uint64_t epoch=atomic_load(&mon_ring.epoch),now=now_ns()/1000,wall=mon_wall();
    struct lw_ticket s={.epoch=epoch,.source_us=u64(frame,0x30),.id=u32(frame,0xb4),
                        .monotonic_us=entered};
    struct lw_cell *c=NULL;
    struct mon_meta a,b;
    const uint64_t end=entered+MON_LIMIT_US;
    const struct lw_ticket *old=&mon_ring.last_offer;
    if(!s.id || !s.source_us || !wall || now<entered || !mon_budget(epoch,end) ||
       (old->epoch==epoch && (s.id<=old->id || s.source_us<=old->source_us ||
                              entered<=old->monotonic_us)))goto reject;
    s.wall_ms=wall-(now-entered)/1000;
    for (int i=0;i<2;i++) {
        unsigned z=LW_FREE;
        if (atomic_compare_exchange_strong(&mon_ring.cells[i].state,&z,LW_FILLING)) {
            c=&mon_ring.cells[i];break;
        }
    }
    const size_t n=atomic_load(&preview_count);
    if(!c || !n)goto reject;
    if(!mon_colour(&a)){atomic_fetch_add(&mon_no_metadata,1);goto reject;}
    float black;
    if(!mon_raster(&mon_work,src,bytes,dpc_sites,n,a.camera.video_iso,c->phase,&black,epoch,end))goto reject;
    if(!mon_colour(&b) || memcmp(&a,&b,sizeof a)){
        atomic_fetch_add(&mon_no_metadata,1);goto reject;
    }
    s.m[0]=a.camera.red;s.m[1]=a.camera.blue;s.m[11]=a.gain;
    memcpy(s.m+2,default_meta.matrix,sizeof(float)*9);
    c->stamp=s;
    return c;
reject:
    if (c) atomic_store(&c->state,LW_FREE);
    atomic_fetch_add(&mon_rejected,1);
    atomic_store(&mon_busy,0);
    return NULL;
}

static void mon_finish(struct lw_cell *c,int good,uint64_t entered) {
    uint64_t now=now_ns()/1000;
    uint64_t cost=now>=entered ? now-entered : UINT64_MAX;
    unsigned value=(unsigned)(cost>UINT32_MAX?UINT32_MAX:cost);
    unsigned old=atomic_load(&mon_cost_max);
    while(old<value && !atomic_compare_exchange_weak(&mon_cost_max,&old,value)){}
    if(cost>=MON_LIMIT_US || !good) {
        atomic_fetch_add(&mon_overruns,1);
        mon_cut();
    }
    if(!c)return;
    if(good && mon_budget(c->stamp.epoch,entered+MON_LIMIT_US)) {
        mon_ring.last_offer=c->stamp;
        atomic_store(&c->state,LW_READY);
        atomic_fetch_add(&mon_offered,1);
    }else atomic_store(&c->state,LW_FREE);
    atomic_store(&mon_busy,0);
}
static int mon_check(unsigned pid,uint64_t wall,uint64_t *lease) {
    static uint64_t last_ms;
    int ok=mon_idle()?mon_authorized(pid,wall,mon_uptime(),lease):-1;
    if(ok!=1) {
        atomic_store(&mon_permit_us,0);
        if(atomic_load(&mon_initialized) && atomic_load(&mon_ring.epoch) &&
           (ok<0 || wall<last_ms || wall-last_ms>=1000))mon_cut();
        return 0;
    }
    last_ms=wall;
    return 1;
}
static int mon_current(unsigned pid,uint64_t epoch,const struct lw_ticket *s) {
    uint64_t wall=mon_wall(),lease=0;
    return epoch && s->epoch==epoch && epoch>atomic_load(&mon_cut_ms) &&
        wall>=s->wall_ms && wall-s->wall_ms<=100 &&
        mon_check(pid,wall,&lease) && lease==epoch &&
        lw_fresh(&mon_ring,s,now_ns()/1000) && mon_idle();
}
static int mon_send(unsigned pid,int slot,struct lw_ticket *s) {
    uint64_t epoch=mon_out.lease,serial=mon_out.serial+1;
    if(!serial || serial>MON_SAFE_INTEGER || slot<0 || slot>=3 || mon_out.live[slot]>mon_out.acked ||
        !mon_current(pid,epoch,s) || !mon_stage_images(slot,mon_pair,mon_gain_rgb))return 0;
    char buf[192];
    int len=snprintf(buf,sizeof buf,"L1 %u %llu %llu %d %u %llu %llu\n",pid,
        (unsigned long long)epoch,(unsigned long long)serial,slot,s->id,
        (unsigned long long)s->source_us,(unsigned long long)s->wall_ms);
    if(len<=0 || (size_t)len>=sizeof buf || !mon_current(pid,epoch,s) ||
       !mon_stage(MON_ROOT "/serial",0,(const uint8_t*)buf,(size_t)len))return 0;
    mon_out.live[slot]=mon_out.serial=serial;
    return 1;
}
static void mon_report(unsigned pid) {
    char line[352];
    int len=snprintf(line,sizeof line,"{\"schema\":1,\"pid\":%u,\"lease\":%llu,\"serial\":%llu,"
        "\"offered\":%u,\"rejected\":%u,\"unreliable_meta\":%u,\"budget_or_map_failure\":%u,"
        "\"peak_callback_us\":%u,\"step\":%u}\n",pid,
        (unsigned long long)mon_out.lease,(unsigned long long)mon_out.serial,
        atomic_load(&mon_offered),atomic_load(&mon_rejected),atomic_load(&mon_no_metadata),
        atomic_load(&mon_overruns),atomic_load(&mon_cost_max),MON_STEP);
    if(len>0 && (size_t)len<sizeof line)
        (void)mon_stage(MON_ROOT "/stats",0,(const uint8_t*)line,(size_t)len);
}

/* Nonblocking outside the native callback. A disabled worker never enters
 * the camera API. It can discard fresh data but cannot resume an old lease. */
static int mon_tick(unsigned pid) {
    uint64_t wall=mon_wall(),lease=0;
    if(!mon_check(pid,wall,&lease) || lease>wall ||
       lease<=atomic_load(&mon_cut_ms) || lease<mon_out.lease) {
        atomic_store(&mon_permit_us,0);
        return 0;
    }
    if(!atomic_load(&mon_initialized)) {
        lw_init(&mon_ring);
        x2v_roll_init(&mon_curve);
        memset(&mon_work,0,sizeof mon_work);
        atomic_store(&mon_initialized,1);
    }
    int slot=mon_slot(&mon_out,pid,lease);
    if(slot<0) {
        atomic_store(&mon_permit_us,0);
        return 1;
    }
    uint64_t now=now_ns()/1000;
    lw_epoch(&mon_ring,lease);
    atomic_store(&mon_permit_us,now+40000);
    struct lw_ticket s;
    if(lw_consume(&mon_ring,now,&s,mon_pair,sizeof mon_pair))
        (void)mon_send(pid,slot,&s);
    return 1;
}
static void *mon_worker(void *ignored) {
    (void)ignored;
    unsigned pid=(unsigned)getpid();
    uint64_t next_report=0;
    pthread_setname_np(pthread_self(),"x2v-monitor");
    if(setpriority(PRIO_PROCESS,(id_t)syscall(SYS_gettid),8))return NULL;
    if(mkdir(MON_ROOT,0755) && errno!=EEXIST)return NULL;
    while(!atomic_load(&mon_exit)) {
        int active=mon_tick(pid);
        if(active && now_ns()>=next_report) {
            mon_report(pid);
            next_report=now_ns()+1000000000ull;
        }
        usleep(active?12000:100000);
    }
    return NULL;
}
static void mon_start(void) {
    if(isp_view && !pthread_create(&mon_thread,NULL,mon_worker,NULL))mon_started=1;
}
static void mon_quiet(void) {
    atomic_store(&mon_hold,1);
    mon_cut();
}
static void mon_resume(void) {
    mon_cut();
    atomic_store(&mon_hold,0);
}
static void mon_stop(void) {
    atomic_store(&mon_exit,1);
    mon_quiet();
    if(mon_started) { pthread_join(mon_thread,NULL);mon_started=0; }
}
