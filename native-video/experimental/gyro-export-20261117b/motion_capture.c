#define _GNU_SOURCE 1
#include "motion_capture.h"
#include "motion_export.h"
#include <dlfcn.h>
#include <stdarg.h>
#include <stdatomic.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <fcntl.h>
#include <unistd.h>
#include <time.h>
#include <math.h>
#include <errno.h>
#include <sys/stat.h>
#include <sys/syscall.h>

extern int x2v_motion_native_ready(void);
extern int x2v_motion_native_post(const char*);
extern void x2v_motion_native_release(void);
extern unsigned x2v_motion_native_rate(void);
extern void x2v_motion_native_request_rate(unsigned);
extern int x2v_motion_native_position_ready(void);
extern int x2v_motion_native_request_position(void);
extern int x2v_motion_native_position_busy(void);
extern void *__loader_dlsym(void*,const char*,const void*);
#define IQ 4096u
#define FQ 512u
#define PRE 512u
static struct imu_sample iq[IQ],history[PRE];
static struct video_sample fq[FQ];
static _Atomic uint64_t ih,it,fh,ft,imu_seq,imu_overflow,frame_overflow;
static _Atomic uint64_t latest_imu_ns,last_frame_ns,last_frame_source_us,last_frame_step_ns;
static _Atomic int armed,recording_active,released,ibis_setting;
static _Atomic int ibis_record_mode=1;
static _Atomic int ibis_off_mode=0;
static _Atomic int native_mode=-1;
static _Atomic unsigned clip_mode_mask;
struct mode_event {uint64_t ns,caller;int32_t kind,current,requested,applied,force,retry;char reason[88];};
_Static_assert(sizeof(struct mode_event)==128,"IBIS trace ABI");
static struct mode_event mode_events[512];
static unsigned mode_head,mode_count;
static pthread_mutex_t mode_mu=PTHREAD_MUTEX_INITIALIZER;
static void mode_event(const struct mode_event *event) {
    if(pthread_mutex_trylock(&mode_mu))return;
    mode_events[mode_head]=*event;mode_head=(mode_head+1)%512;if(mode_count<512)mode_count++;
    pthread_mutex_unlock(&mode_mu);
}
static pthread_mutex_t mu=PTHREAD_MUTEX_INITIALIZER;
static struct {
    int dir,imu,frames,position;unsigned fps;
    uint64_t count,frame_count,matched,first_ns,last_ns,clip_imu_overflow,clip_frame_overflow,clip_position_overflow,dq_start;
    int io_error,ibis_mode_first;uint64_t position_count;
    unsigned history_count,history_head;
    char name[128];
} C={.dir=-1,.imu=-1,.frames=-1,.position=-1};

static uint64_t now_ns(void) {
    struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static uint64_t clock_ns(clockid_t id) {
    struct timespec t;if(clock_gettime(id,&t))return 0;
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
void x2v_motion_clock(struct x2v_motion_stamp *stamp) {
    stamp->mono_ns=clock_ns(CLOCK_MONOTONIC);stamp->boot_ns=clock_ns(CLOCK_BOOTTIME);stamp->raw_ns=clock_ns(CLOCK_MONOTONIC_RAW);
}
static int write_all(int fd,const void *data,size_t bytes) {
    const unsigned char *p=data;
    while(bytes){ssize_t n=write(fd,p,bytes);if(n<0&&errno==EINTR)continue;if(n<=0)return errno?errno:EIO;p+=n;bytes-=(size_t)n;}
    return 0;
}

/* Passive DQBUF witnesses. No ioctl arguments or return values are changed.
 * Match the exact original timestamp AND sequence before claiming MONOTONIC.
 * Multiple dequeue threads reserve unique slots; a release marker publishes a
 * complete record. Readers check the marker twice before accepting a match. */
struct dq_entry { _Atomic uint64_t pub,source_us,ns,words[12];_Atomic uint32_t seq,flags,fd,request; };
#define DQ_COUNT 2048u
static struct dq_entry dq[DQ_COUNT];
static _Atomic uint64_t dq_serial,ioctl_calls,dq_calls;
static _Atomic unsigned dq_request;
static int trace_dq;
static _Atomic uintptr_t real_ioctl;
struct packet_slot { _Atomic uint64_t pub,ns,words[4]; };
static struct packet_slot packets[1024];
static _Atomic uint64_t packet_serial;
struct position_slot { _Atomic uint64_t pub,ns,request_ns,words[3]; };
#define PQ 1024u
static struct position_slot positions[PQ];
static _Atomic uint64_t position_serial,position_request_ns,position_tail,position_overflow;
static _Atomic unsigned position_hz;
void x2v_motion_position_request_cb(uint64_t at) { atomic_store(&position_request_ns,at); }
void x2v_motion_displacement_cb(uint64_t at,const void *data) {
    if(atomic_load(&released))return;
    uint64_t serial=atomic_fetch_add_explicit(&position_serial,1,memory_order_relaxed)+1;
    struct position_slot *s=&positions[serial%PQ];atomic_store_explicit(&s->pub,0,memory_order_release);s->ns=at;
    uint64_t requested=atomic_exchange(&position_request_ns,0);
    s->request_ns=requested&&at>=requested&&at-requested<2000000000ull?requested:0;
    unsigned char raw[24]={0};memcpy(raw,data,17);
    int32_t mode=atomic_load(&native_mode);memcpy(raw+20,&mode,4);
    for(unsigned k=0;k<3;k++){uint64_t w;memcpy(&w,raw+k*8,8);s->words[k]=w;}
    atomic_store_explicit(&s->pub,serial,memory_order_release);
}
void x2v_motion_packet_cb(uint64_t at,const void *data) {
    if(atomic_load(&released))return;
    uint64_t serial=atomic_fetch_add_explicit(&packet_serial,1,memory_order_relaxed)+1;
    struct packet_slot *s=&packets[serial%1024];atomic_store_explicit(&s->pub,0,memory_order_release);s->ns=at;
    unsigned char raw[32]={0};memcpy(raw,data,30);
    for(unsigned k=0;k<4;k++){uint64_t w;memcpy(&w,raw+k*8,8);s->words[k]=w;}
    atomic_store_explicit(&s->pub,serial,memory_order_release);
}
void x2v_motion_mode_cb(uint64_t at,int mode) {
    atomic_store_explicit(&native_mode,mode,memory_order_release);
    if(mode>=0&&mode<32&&atomic_load_explicit(&armed,memory_order_acquire))atomic_fetch_or_explicit(&clip_mode_mask,1u<<mode,memory_order_relaxed);
    struct mode_event event={.ns=at,.kind=0,.current=mode,.requested=mode,.applied=mode};mode_event(&event);
}
void x2v_motion_request_cb(uint64_t at,uint64_t caller,int force,int current,int requested,int applied,int retry,const void *qstring) {
    struct mode_event event={.ns=at,.caller=caller,.kind=1,.current=current,.requested=requested,.applied=applied,.force=force,.retry=retry};
    if(qstring) {
        const uint16_t *p;int64_t length;memcpy(&p,(const char*)qstring+8,8);memcpy(&length,(const char*)qstring+16,8);
        if((uintptr_t)p>4096 && length>0 && length<4096)for(unsigned k=0;k<sizeof event.reason-1 && (int64_t)k<length;k++)event.reason[k]=p[k]>=32&&p[k]<127?(char)p[k]:'?';
    }
    mode_event(&event);
}
int ioctl(int fd,unsigned long request,...) {
    va_list args;va_start(args,request);void *arg=va_arg(args,void*);va_end(args);
    uintptr_t addr=atomic_load_explicit(&real_ioctl,memory_order_acquire);
    if(!addr){void *p=__loader_dlsym(RTLD_NEXT,"ioctl",(void*)&ioctl);memcpy(&addr,&p,sizeof addr);if(addr)atomic_store_explicit(&real_ioctl,addr,memory_order_release);}
    int (*next)(int,unsigned long,void*);memcpy(&next,&addr,sizeof next);
    if(!next){errno=ENOSYS;return -1;}
    int rc=next(fd,request,arg);int saved_errno=errno;
    atomic_fetch_add_explicit(&ioctl_calls,1,memory_order_relaxed);
    if(((uint32_t)request&0xffffu)==0x5611u) {
        atomic_fetch_add_explicit(&dq_calls,1,memory_order_relaxed);atomic_store(&dq_request,(uint32_t)request);
    }
    if(!rc && ((uint32_t)request&0xffffu)==0x5611u && (((uint32_t)request>>16)&0x3fffu)>=84u && arg && !atomic_load_explicit(&released,memory_order_relaxed)) {
        uint32_t flags,seq;int64_t sec,usec;
        unsigned bytes=((uint32_t)request>>16)&0x3fffu;
        memcpy(&flags,(const char*)arg+12,4);memcpy(&sec,(const char*)arg+24,8);memcpy(&usec,(const char*)arg+32,8);
        /* DJI's 96-byte ABI adds an 8-byte field after timeval. Exact raw
         * timestamp + frame ID matches proved sequence at +64, not +56. */
        memcpy(&seq,(const char*)arg+(bytes==96?64:56),4);
        {
            uint64_t serial=atomic_fetch_add_explicit(&dq_serial,1,memory_order_relaxed)+1;
            struct dq_entry *p=&dq[serial%DQ_COUNT];atomic_store_explicit(&p->pub,0,memory_order_release);
            p->source_us=sec>=0&&usec>=0&&usec<1000000?(uint64_t)sec*1000000ull+(uint64_t)usec:0;p->seq=seq;p->flags=flags;
            if(trace_dq){p->ns=now_ns();p->fd=(uint32_t)fd;p->request=(uint32_t)request;for(unsigned k=0;k<12;k++){uint64_t word=0;unsigned size=((uint32_t)request>>16)&0x3fffu;if((k+1)*8<=size)memcpy(&word,(const char*)arg+k*8,8);p->words[k]=word;}}
            atomic_store_explicit(&p->pub,serial,memory_order_release);
        }
    }
    errno=saved_errno;return rc;
}
void x2v_motion_imu_cb(uint64_t at,const void *payload) {
    if(atomic_load_explicit(&released,memory_order_relaxed))return;
    uint64_t h=atomic_load_explicit(&ih,memory_order_relaxed),t=atomic_load_explicit(&it,memory_order_acquire);
    if(h-t>=IQ){atomic_fetch_add_explicit(&imu_overflow,1,memory_order_relaxed);return;}
    struct imu_sample *s=&iq[h%IQ];s->ns=at;s->seq=atomic_fetch_add_explicit(&imu_seq,1,memory_order_relaxed);
    s->boot_ns=clock_ns(CLOCK_BOOTTIME);s->raw_ns=clock_ns(CLOCK_MONOTONIC_RAW);
    memcpy(s->v,payload,24);s->native_flag=((const unsigned char*)payload)[24];
    struct timespec kernel;
    if(!syscall(SYS_clock_gettime,CLOCK_MONOTONIC,&kernel)) {
        int64_t delta=((int64_t)kernel.tv_sec*1000000000ll+kernel.tv_nsec-(int64_t)at)/1000;
        s->kernel_mono_delta_us=delta>=INT32_MIN+1ll&&delta<=INT32_MAX?(int32_t)delta:INT32_MIN;
    }else s->kernel_mono_delta_us=INT32_MIN;
    atomic_store_explicit(&ih,h+1,memory_order_release);
    atomic_store_explicit(&latest_imu_ns,at,memory_order_release);
}
void x2v_motion_frame(uint32_t index,uint32_t sequence,uint64_t source_us,const struct x2v_motion_stamp *stamp) {
    if(!atomic_load_explicit(&armed,memory_order_acquire))return;
    uint64_t h=atomic_load_explicit(&fh,memory_order_relaxed),t=atomic_load_explicit(&ft,memory_order_acquire);
    if(h-t>=FQ){atomic_fetch_add_explicit(&frame_overflow,1,memory_order_relaxed);return;}
    struct video_sample *s=&fq[h%FQ];s->ns=stamp->mono_ns;s->source_us=source_us;
    s->boot_ns=stamp->boot_ns;s->raw_ns=stamp->raw_ns;
    s->index=index;s->sequence=sequence;s->flags=0;s->clock_matched=0;
    uint64_t end=atomic_load_explicit(&dq_serial,memory_order_acquire);
    for(unsigned k=0;k<DQ_COUNT && end>k;k++) {
        uint64_t serial=end-k;struct dq_entry *p=&dq[serial%DQ_COUNT];
        if(atomic_load_explicit(&p->pub,memory_order_acquire)!=serial)continue;
        uint64_t timestamp=p->source_us;uint32_t seq=p->seq,flags=p->flags;
        if(atomic_load_explicit(&p->pub,memory_order_acquire)!=serial)continue;
        if(timestamp==source_us && seq==sequence){s->flags=flags;s->clock_matched=1;break;}
    }
    atomic_store_explicit(&fh,h+1,memory_order_release);
    uint64_t previous=atomic_exchange_explicit(&last_frame_source_us,source_us,memory_order_acq_rel);
    if(previous&&source_us>previous)atomic_store(&last_frame_step_ns,(source_us-previous)*1000ull);
    atomic_store_explicit(&last_frame_ns,stamp->mono_ns,memory_order_release);
}
int x2v_motion_ibis_policy(int native_mode) {
    if(atomic_load_explicit(&released,memory_order_acquire))return native_mode;
    int desired=atomic_load_explicit(&ibis_setting,memory_order_relaxed);
    /* Off/Hold/Centering and other native safety requests always win. The
     * native setIbisMode still owns readiness, pending jobs and suspend. */
    if(native_mode==1 || native_mode==2) {
        /* Stock 'ibis not enabled' explicitly requests Normal(0), not Off(4).
         * Off parks the mechanism and visibly shifts/rotates the image. */
        if(!desired)return atomic_load(&ibis_off_mode);
        if(atomic_load_explicit(&recording_active,memory_order_acquire))return atomic_load(&ibis_record_mode);
    }
    return native_mode;
}
int x2v_motion_video_armed(void) { return atomic_load(&recording_active)&&atomic_load(&ibis_setting)&&!atomic_load(&released); }
void x2v_motion_recording(int active) {
    if(atomic_load_explicit(&released,memory_order_acquire))return;
    atomic_store_explicit(&recording_active,active!=0,memory_order_release);
    x2v_motion_native_post("updateIbisMode");
}
static void consume_locked(void) {
    uint64_t pos=atomic_load(&position_tail),end=atomic_load(&position_serial);
    while(pos<end) {
        if(end-pos>PQ){uint64_t skipped=end-pos-PQ;pos+=skipped;atomic_fetch_add(&position_overflow,skipped);}
        uint64_t serial=pos+1;struct position_slot *s=&positions[serial%PQ];
        if(atomic_load_explicit(&s->pub,memory_order_acquire)!=serial)break;
        uint64_t record[6]={s->ns,serial,s->request_ns,s->words[0],s->words[1],s->words[2]};
        if(atomic_load_explicit(&s->pub,memory_order_acquire)!=serial)continue;
        if(C.position>=0){int e=write_all(C.position,record,sizeof record);if(e&&!C.io_error)C.io_error=e;C.position_count++;}
        pos=serial;
    }
    atomic_store(&position_tail,pos);
    uint64_t t=atomic_load_explicit(&it,memory_order_relaxed),h=atomic_load_explicit(&ih,memory_order_acquire);
    while(t<h) {
        struct imu_sample s=iq[t%IQ];history[C.history_head]=s;C.history_head=(C.history_head+1)%PRE;if(C.history_count<PRE)C.history_count++;
        if(C.imu>=0){int e=write_all(C.imu,&s,sizeof s);if(e&&!C.io_error)C.io_error=e;C.count++;if(!C.first_ns)C.first_ns=s.ns;C.last_ns=s.ns;}
        t++;
    }
    atomic_store_explicit(&it,t,memory_order_release);
    t=atomic_load_explicit(&ft,memory_order_relaxed);h=atomic_load_explicit(&fh,memory_order_acquire);
    while(t<h) {
        struct video_sample s=fq[t%FQ];
        if(C.frames>=0){int e=write_all(C.frames,&s,sizeof s);if(e&&!C.io_error)C.io_error=e;C.frame_count++;C.matched+=s.clock_matched;}
        t++;
    }
    atomic_store_explicit(&ft,t,memory_order_release);
}
static int header(int fd,const char *magic,unsigned size) {
    unsigned char h[16]={0};memcpy(h,magic,8);memcpy(h+8,&size,4);h[12]=1;return write_all(fd,h,16);
}
#ifndef X2V_MOTION_EXPORT_PREFERENCE
#define X2V_MOTION_EXPORT_PREFERENCE "/blackbox/x2v-native-20261011/product/gyro-export.enabled"
#endif
static int export_enabled(void) {
    char value=0;
    int fd=open(X2V_MOTION_EXPORT_PREFERENCE,O_RDONLY|O_CLOEXEC);
    if(fd>=0){ssize_t n=read(fd,&value,1);close(fd);if(n!=1)return 0;}
    return value=='1';
}
int x2v_motion_begin(int dirfd,unsigned fps) {
    /* Latch this preference per take. No telemetry files, export work or
     * post-roll wait when disabled. Native IBIS has its own recording
     * lifecycle and must continue regardless of the export preference. */
    if(!export_enabled())return 0;
    if(!x2v_motion_native_ready() || atomic_load(&released))return ENODEV;
    if(fps<1||fps>120)return EINVAL;
    pthread_mutex_lock(&mu);
    if(C.dir>=0){pthread_mutex_unlock(&mu);return EBUSY;}
    consume_locked();C.dir=dup(dirfd);C.fps=fps;C.count=C.frame_count=C.matched=C.first_ns=C.last_ns=C.position_count=0;C.io_error=0;
    C.clip_imu_overflow=atomic_load(&imu_overflow);C.clip_frame_overflow=atomic_load(&frame_overflow);C.clip_position_overflow=atomic_load(&position_overflow);C.dq_start=atomic_load(&dq_serial);
    atomic_store(&last_frame_ns,0);atomic_store(&last_frame_source_us,0);atomic_store(&last_frame_step_ns,1000000000ull/fps);
    C.ibis_mode_first=atomic_load(&native_mode);atomic_store(&clip_mode_mask,C.ibis_mode_first>=0&&C.ibis_mode_first<32?1u<<C.ibis_mode_first:0);
    C.imu=openat(dirfd,"motion.imu",O_RDWR|O_CREAT|O_EXCL|O_CLOEXEC,0644);
    C.frames=openat(dirfd,"motion.frames",O_RDWR|O_CREAT|O_EXCL|O_CLOEXEC,0644);
    C.position=openat(dirfd,"motion.displacement",O_RDWR|O_CREAT|O_EXCL|O_CLOEXEC,0644);
    int error=C.dir<0||C.imu<0||C.frames<0||C.position<0?errno:0;
    if(!error){error=header(C.imu,"X2VIMU4",sizeof(struct imu_sample));if(!error)error=header(C.frames,"X2VFRM2",sizeof(struct video_sample));if(!error)error=header(C.position,"X2VPOS2",48);}
    if(error){if(C.imu>=0)close(C.imu);if(C.frames>=0)close(C.frames);if(C.position>=0)close(C.position);if(C.dir>=0)close(C.dir);C.dir=C.imu=C.frames=C.position=-1;pthread_mutex_unlock(&mu);return error;}
    fchmod(C.imu,0644);fchmod(C.frames,0644);
    char link[64],name[512];snprintf(link,sizeof link,"/proc/self/fd/%d",dirfd);ssize_t len=readlink(link,name,sizeof name-1);
    if(len>0){name[len]=0;char *b=strrchr(name,'/');snprintf(C.name,sizeof C.name,"%.120s",b?b+1:name);}else strcpy(C.name,"clip");
    for(unsigned k=0;k<C.history_count;k++) {
        const struct imu_sample *s=&history[(C.history_head+PRE-C.history_count+k)%PRE];int e=write_all(C.imu,s,sizeof *s);if(e&&!C.io_error)C.io_error=e;C.count++;if(!C.first_ns)C.first_ns=s->ns;C.last_ns=s->ns;
    }
    atomic_store_explicit(&armed,1,memory_order_release);
    pthread_mutex_unlock(&mu);x2v_motion_native_post("updateIbisMode");
    if(atomic_load(&position_hz)&&x2v_motion_native_request_position())x2v_motion_native_post("updateImuState");
    return 0;
}
static int finish_locked(unsigned written) {
    consume_locked();
    if(C.position>=0&&fsync(C.position)&&!C.io_error)C.io_error=errno;
    int pfd=openat(C.dir,"motion.packets",O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0644);
    if(pfd>=0){
        header(pfd,"X2VPK1",48);uint64_t end=atomic_load(&packet_serial),begin=end>1023?end-1023:1;
        for(uint64_t serial=begin;serial<=end;serial++){
            struct packet_slot *s=&packets[serial%1024];if(atomic_load_explicit(&s->pub,memory_order_acquire)!=serial)continue;
            uint64_t record[6]={s->ns,serial,s->words[0],s->words[1],s->words[2],s->words[3]};
            if(atomic_load_explicit(&s->pub,memory_order_acquire)==serial)write_all(pfd,record,sizeof record);
        }
        fchmod(pfd,0644);fsync(pfd);close(pfd);
    }
    struct mode_event *events=malloc(sizeof mode_events);
    if(events){
        pthread_mutex_lock(&mode_mu);unsigned n=mode_count;
        for(unsigned k=0;k<n;k++)events[k]=mode_events[(mode_head+512-n+k)%512];
        pthread_mutex_unlock(&mode_mu);
        int mfd=openat(C.dir,"motion.ibis",O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0644);
        if(mfd>=0){header(mfd,"X2VIB1",sizeof(struct mode_event));write_all(mfd,events,n*sizeof *events);fchmod(mfd,0644);fsync(mfd);close(mfd);}
        free(events);
    }
    if(trace_dq) {
        int dfd=openat(C.dir,"motion.dqbuf",O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0644);
        if(dfd>=0){
            header(dfd,"X2VDQ1",128);uint64_t end=atomic_load(&dq_serial),begin=C.dq_start+1;
            if(end>=DQ_COUNT && begin<=end-DQ_COUNT)begin=end-DQ_COUNT+1;
            for(uint64_t serial=begin;serial<=end;serial++) {
                struct dq_entry *p=&dq[serial%DQ_COUNT];if(atomic_load_explicit(&p->pub,memory_order_acquire)!=serial)continue;
                struct {uint64_t ns;uint32_t request,fd;uint64_t serial;uint32_t bytes,reserved;uint64_t words[12];} record;
                _Static_assert(sizeof record==128,"DQ trace ABI");
                record.ns=p->ns;record.request=p->request;record.fd=p->fd;record.serial=serial;record.bytes=(record.request>>16)&0x3fffu;record.reserved=0;
                for(unsigned k=0;k<12;k++)record.words[k]=p->words[k];
                if(atomic_load_explicit(&p->pub,memory_order_acquire)==serial)write_all(dfd,&record,sizeof record);
            }
            fchmod(dfd,0644);fsync(dfd);close(dfd);
        }
    }
    if(fsync(C.imu)&&!C.io_error)C.io_error=errno;if(fsync(C.frames)&&!C.io_error)C.io_error=errno;
    struct video_sample *frames=calloc((size_t)C.frame_count+1,sizeof *frames);
    if(!frames)return ENOMEM;
    lseek(C.frames,16,SEEK_SET);size_t bytes=C.frame_count*sizeof *frames,have=0;
    while(have<bytes){ssize_t n=read(C.frames,(char*)frames+have,bytes-have);if(n<=0)break;have+=(size_t)n;}
    size_t nf=have/sizeof *frames;
    uint64_t frame_gap_events=0,frame_missing=0,late_gap_events=0,nonforward_events=0;
    for(size_t k=1;k<nf;k++) {
        /* Native frame IDs wrap as uint32. Encoder counters cannot reveal a
         * frame already missing upstream; keep startup and later gaps apart. */
        uint32_t delta=frames[k].sequence-frames[k-1].sequence;
        if(delta>1 && delta<0x80000000u) {
            frame_gap_events++;frame_missing+=delta-1;
            if(k>=C.fps)late_gap_events++;
        }else if(delta!=1)nonforward_events++;
    }
    char quality[512];
    snprintf(quality,sizeof quality,"\"native_frame_id_gap_events\":%llu,\"native_frame_id_missing_frames\":%llu,\"native_frame_id_gap_events_after_first_second\":%llu,\"native_frame_id_nonforward_events\":%llu,\"ibis_displacement_samples\":%llu,\"ibis_displacement_queue_overflow\":%llu,\"ibis_displacement_requested_hz\":%u,",
             (unsigned long long)frame_gap_events,(unsigned long long)frame_missing,
             (unsigned long long)late_gap_events,(unsigned long long)nonforward_events,
             (unsigned long long)C.position_count,
             (unsigned long long)(atomic_load(&position_overflow)-C.clip_position_overflow),atomic_load(&position_hz));
    int gfd=openat(C.dir,"motion.gcsv",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0644);int err=gfd<0?errno:C.io_error;
    FILE *g=gfd>=0?fdopen(gfd,"w"):NULL;if(gfd>=0&&!g){close(gfd);err=errno;}
    if(g){
        fchmod(gfd,0644);
        fprintf(g,"GYROFLOW IMU LOG\nversion,1.3\nid,X2V_X2DII_NATIVE\norientation,XYZ\nnote,native samples; gyro unit and axis mapping pending motion calibration\nfwversion,20261117b\nvendor,Hasselblad X2D II\nvideofilename,%s.mov\ntscale,0.000000001\ngscale,1\nascale,1\nt,gx,gy,gz,ax,ay,az\n",C.name);
        struct motion_export_info info;
        int export_error=x2v_motion_export(g,C.imu,frames,nf,C.fps,written,&info);if(export_error&&!err)err=export_error;
        if(fflush(g)||fsync(gfd))err=errno?errno:EIO;if(fclose(g)&&!err)err=errno;
        /* Do not publish a plausibly valid GCSV when timing coverage failed.
         * The exact, unmodified raw IMU/frames remain available for recovery. */
        if(err)unlinkat(C.dir,"motion.gcsv",0);
        int jfd=openat(C.dir,"motion.json",O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0644);
        if(jfd>=0){char out[3072];int n=snprintf(out,sizeof out,
            "{\"schema\":2,%s\"source\":\"native IbisControl IMU callback\",\"synthetic\":false,\"imu_timestamp\":\"CLOCK_MONOTONIC callback receive time\",\"imu_hardware_timestamp\":false,\"paired_clocks\":[\"CLOCK_MONOTONIC\",\"CLOCK_BOOTTIME\",\"CLOCK_MONOTONIC_RAW\"],\"samples\":%llu,\"imu_rate_hz\":%.6f,\"video_frames\":%zu,\"written_frames\":%u,\"dqbuf_matched_frames\":%llu,\"v4l2_clock_monotonic_verified\":%s,\"source_cadence_verified\":%s,\"receiver_offset_ns\":%lld,\"receiver_jitter_ns\":%llu,\"v4l2_flags_first\":%u,\"ioctl_calls\":%llu,\"dqbuf_calls\":%llu,\"dqbuf_request\":%u,\"frame_mapping_complete\":%s,\"video_epoch_ns\":%llu,\"imu_queue_overflow\":%llu,\"frame_queue_overflow\":%llu,\"exported_samples\":%llu,\"interpolated_boundaries\":%llu,\"video_start_covered\":%s,\"video_end_covered\":%s,\"gyro_units\":\"rad/s assumed, not motion-calibrated\",\"accel_units\":\"g, static norm checked\",\"orientation\":\"XYZ provisional\",\"ibis_requested\":%s,\"ibis_native_first\":%d,\"ibis_native_last\":%d,\"ibis_native_mode_mask\":%u,\"ibis_active_observed\":%s,\"ibis_displacement_compensation\":false,\"sync_phase_calibrated\":false,\"time_map\":\"%s\",\"error\":%d}\n",
            quality,(unsigned long long)C.count,C.count>1&&C.last_ns>C.first_ns?(double)(C.count-1)*1e9/(double)(C.last_ns-C.first_ns):0,nf,written,(unsigned long long)C.matched,info.clock_verified?"true":"false",info.source_cadence_verified?"true":"false",(long long)info.receiver_offset_ns,(unsigned long long)info.receiver_jitter_ns,nf?frames[0].flags:0,(unsigned long long)atomic_load(&ioctl_calls),(unsigned long long)atomic_load(&dq_calls),atomic_load(&dq_request),nf==written&&nf?"true":"false",(unsigned long long)info.epoch_ns,(unsigned long long)(atomic_load(&imu_overflow)-C.clip_imu_overflow),(unsigned long long)(atomic_load(&frame_overflow)-C.clip_frame_overflow),(unsigned long long)info.exported,(unsigned long long)info.interpolated,info.start_covered?"true":"false",info.end_covered?"true":"false",atomic_load(&ibis_setting)?"true":"false",C.ibis_mode_first,atomic_load(&native_mode),atomic_load(&clip_mode_mask),(atomic_load(&clip_mode_mask)&4u)?"true":"false",x2v_motion_time_map(&info),err);
            fchmod(jfd,0644);
            if(n<0||(size_t)n>=sizeof out){if(!err)err=EOVERFLOW;}
            else {int e=write_all(jfd,out,(size_t)n);if(e&&!err)err=e;}
            if(fsync(jfd)&&!err)err=errno;close(jfd);
        }else if(!err)err=errno;
    }
    free(frames);return err;
}
int x2v_motion_end(unsigned written) {
    if(!atomic_exchange_explicit(&armed,0,memory_order_acq_rel))return 0;
    /* Wait for measured coverage, not an unconditional 200ms sleep. The
     * callback time is no earlier than the fitted source-clock lower envelope;
     * one last native frame interval covers the MOV endpoint, even after a
     * skipped source frame. Already-arrived post-roll needs no wait at all. */
    uint64_t begin=now_ns(),last=atomic_load_explicit(&last_frame_ns,memory_order_acquire);
    uint64_t target=last+atomic_load(&last_frame_step_ns);
    while(last&&atomic_load_explicit(&latest_imu_ns,memory_order_acquire)<target&&now_ns()-begin<500000000ull)usleep(1000);
    fprintf(stderr,"X2V_MOTION postroll_wait_us=%llu\n",(unsigned long long)((now_ns()-begin)/1000));
    if(atomic_load(&position_hz)) {
        /* One final, real displacement read after video-end gyro coverage.
         * This brackets the endpoint instead of extrapolating an old pose. */
        uint64_t limit=now_ns()+100000000ull;
        while(x2v_motion_native_position_busy()&&now_ns()<limit)usleep(1000);
        uint64_t before=atomic_load(&position_serial);
        if(x2v_motion_native_request_position())x2v_motion_native_post("updateImuState");
        while(atomic_load(&position_serial)==before&&now_ns()<limit)usleep(1000);
    }
    pthread_mutex_lock(&mu);
    int e=C.dir>=0?finish_locked(written):ENODEV;
    if(C.imu>=0)close(C.imu);if(C.frames>=0)close(C.frames);if(C.position>=0)close(C.position);if(C.dir>=0)close(C.dir);C.dir=C.imu=C.frames=C.position=-1;
    pthread_mutex_unlock(&mu);x2v_motion_native_post("updateIbisMode");return e;
}
void x2v_motion_release(void) {
    atomic_store(&recording_active,0);atomic_store(&armed,0);atomic_store(&released,1);x2v_motion_native_release();
}
static int read_setting(void) {
    char c=0;int fd=open("/blackbox/x2v-native-20261011/product/video-ibis.enabled",O_RDONLY|O_CLOEXEC);
    if(fd>=0){read(fd,&c,1);close(fd);}return c=='1';
}
static int read_policy(void) {
    /* Diagnostic only: 2 probes still Active; 4 probes parking Off. Default
     * video uses Half while enabled and stock disabled's Normal while off. */
    char c=0;int fd=open("/blackbox/x2v-native-20261011/product/video-ibis.policy",O_RDONLY|O_CLOEXEC);
    if(fd>=0){read(fd,&c,1);close(fd);}return c=='2'?2:c=='4'?4:1;
}
static unsigned read_rate(void) {
    char value[16]={0};int fd=open("/blackbox/x2v-native-20261011/product/video-imu.hz",O_RDONLY|O_CLOEXEC);
    if(fd>=0){read(fd,value,sizeof value-1);close(fd);}unsigned hz=(unsigned)atoi(value);
    /* 24/25/30fps PRAW+200Hz passed on-camera with zero queue overflow. */
    return hz==60||hz==100||hz==200||hz==250?hz:200;
}
static uint64_t read_position_request(void) {
    char value[32]={0};int fd=open("/blackbox/x2v-native-20261011/product/video-ibis-displacement.request",O_RDONLY|O_CLOEXEC);
    if(fd>=0){read(fd,value,sizeof value-1);close(fd);}return strtoull(value,NULL,10);
}
static unsigned read_position_rate(void) {
    char value[16]={0};int fd=open("/blackbox/x2v-native-20261011/product/video-ibis-position.hz",O_RDONLY|O_CLOEXEC);
    /* Keep the actual actuator trajectory whenever video IBIS is selected.
     * Body gyro alone cannot describe the stabilized image. No inferred unit
     * conversion or image correction is applied to these native observations.
     * An explicit diagnostic file, including zero, overrides this default. */
    if(fd<0)return atomic_load(&ibis_setting)?50:0;
    if(fd>=0){read(fd,value,sizeof value-1);close(fd);}unsigned hz=(unsigned)atoi(value);
    return hz==5||hz==10||hz==20||hz==50?hz:0;
}
static void position_status(void) {
    uint64_t serial=atomic_load(&position_serial),at=0,requested=0;unsigned char raw[24]={0};
    if(serial) {
        struct position_slot *s=&positions[serial%PQ];
        if(atomic_load_explicit(&s->pub,memory_order_acquire)==serial) {
            at=s->ns;requested=s->request_ns;for(unsigned k=0;k<3;k++){uint64_t word=s->words[k];memcpy(raw+k*8,&word,8);}
            if(atomic_load_explicit(&s->pub,memory_order_acquire)!=serial)at=0;
        }
    }
    char hex[35];for(unsigned k=0;k<17;k++)snprintf(hex+k*2,3,"%02x",raw[k]);
    char text[448];int n=snprintf(text,sizeof text,"{\"native_query_available\":%s,\"responses\":%llu,\"requested_hz\":%u,\"busy\":%s,\"overflow\":%llu,\"last_mono_ns\":%llu,\"request_mono_ns\":%llu,\"round_trip_ns\":%llu,\"native_response_hex\":\"%s\",\"units_verified\":false}\n",x2v_motion_native_position_ready()?"true":"false",(unsigned long long)serial,atomic_load(&position_hz),x2v_motion_native_position_busy()?"true":"false",(unsigned long long)atomic_load(&position_overflow),(unsigned long long)at,(unsigned long long)requested,(unsigned long long)(requested&&at>=requested?at-requested:0),hex);
    int fd=open("/tmp/x2v-live/position-status.tmp",O_CREAT|O_TRUNC|O_WRONLY|O_CLOEXEC,0644);
    if(fd>=0){if(n>0&&(size_t)n<sizeof text)write_all(fd,text,(size_t)n);close(fd);rename("/tmp/x2v-live/position-status.tmp","/tmp/x2v-live/position-status.json");}
}
static void status(uint64_t at,uint64_t before,uint64_t before_ns) {
    char text[640];uint64_t count=atomic_load(&imu_seq);
    int n=snprintf(text,sizeof text,"{\"schema\":1,\"pid\":%d,\"mono_ns\":%llu,\"imu_samples\":%llu,\"imu_rate_hz\":%.4f,\"requested_hz\":%u,\"recording\":%s,\"ibis_requested\":%s,\"ibis_run_mode\":%d,\"ibis_native_mode\":%d,\"imu_overflow\":%llu,\"frame_overflow\":%llu,\"native_ready\":%s}\n",(int)getpid(),(unsigned long long)at,(unsigned long long)count,before_ns&&at>before_ns?(double)(count-before)*1e9/(at-before_ns):0,x2v_motion_native_rate(),atomic_load(&recording_active)?"true":"false",atomic_load(&ibis_setting)?"true":"false",atomic_load(&ibis_record_mode),atomic_load(&native_mode),(unsigned long long)atomic_load(&imu_overflow),(unsigned long long)atomic_load(&frame_overflow),x2v_motion_native_ready()?"true":"false");
    int fd=open("/tmp/x2v-live/motion-status.tmp",O_CREAT|O_TRUNC|O_WRONLY|O_CLOEXEC,0644);
    if(fd>=0){if(n>0&&(size_t)n<sizeof text)write_all(fd,text,(size_t)n);close(fd);rename("/tmp/x2v-live/motion-status.tmp","/tmp/x2v-live/motion-status.json");}
}
static void *worker(void *unused) {
    (void)unused;uint64_t next=0,status_at=0,previous_count=0,position_request=0,position_next=0;int old=-1;
    while(!atomic_load(&released)) {
        pthread_mutex_lock(&mu);consume_locked();pthread_mutex_unlock(&mu);
        uint64_t at=now_ns();
        if(at>=next){atomic_store(&position_hz,read_position_rate());uint64_t request=read_position_request();if(request&&request!=position_request){position_request=request;x2v_motion_native_request_position();}}
        unsigned phz=atomic_load(&position_hz);
        if(phz&&atomic_load(&armed)&&at>=position_next) {
            if(x2v_motion_native_request_position())x2v_motion_native_post("updateImuState");
            position_next=at+1000000000ull/phz;
        }
        if(at>=next) {
            int setting=read_setting(),policy=read_policy();
            atomic_store(&ibis_setting,setting);
            int mode=policy==2?2:1,off=policy==4?4:0;
            int old_mode=atomic_exchange(&ibis_record_mode,mode);
            int old_off=atomic_exchange(&ibis_off_mode,off);
            if(!atomic_load(&armed))x2v_motion_native_request_rate(read_rate());
            x2v_motion_native_post("updateImuState");
            if(setting!=old||old_mode!=mode||old_off!=off) {
                x2v_motion_native_post("updateIbisMode");old=setting;
            }
            next=at+500000000ull;
        }
        if(at>=status_at+1000000000ull){status(at,previous_count,status_at);position_status();previous_count=atomic_load(&imu_seq);status_at=at;}
        usleep(10000);
    }
    return NULL;
}
__attribute__((constructor)) static void init_capture(void) {
    const char *on=getenv("X2V_MOTION_CAPTURE");if(!on||strcmp(on,"NATIVE_MOTION_20261117"))return;
    atomic_store(&ibis_setting,read_setting());
    int policy=read_policy();atomic_store(&ibis_record_mode,policy==2?2:1);atomic_store(&ibis_off_mode,policy==4?4:0);
    trace_dq=getenv("X2V_MOTION_TRACE_DQ")!=NULL;
    pthread_t t;int e=pthread_create(&t,NULL,worker,NULL);if(!e)pthread_detach(t);
    fprintf(stderr,"X2V_MOTION capture worker error=%d\n",e);
}
