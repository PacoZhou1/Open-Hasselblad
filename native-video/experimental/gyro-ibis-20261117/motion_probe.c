#define _GNU_SOURCE 1
#include <dlfcn.h>
#include <link.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <unistd.h>
#include <errno.h>
extern int *__errno(void);
int *__errno_location(void) { return __errno(); }

/* Native payloads are recorded without a unit conversion. The sample timestamp
 * is CLOCK_MONOTONIC at the native callback, NOT an invented MCU sample time.
 * The capture build additionally uses the native IBIS state policy and owner
 * thread. It never sends raw motor, calibration or ISP commands. */
struct sample { uint64_t mono_ns; uint64_t seq; float imu[6]; };
_Static_assert(sizeof(struct sample)==40,"binary sample ABI");
#define RING 4096u
static struct sample ring[RING];
static _Atomic uint64_t head,tail,lost,count,first_ns,last_ns;
static _Atomic uintptr_t control;
static _Atomic int ready,done,stream_started;
static uintptr_t base;
static int known_image;
static unsigned rate;
static void (*original_signal)(void*,const void*);
static void (*original_update)(void*);
static uint64_t mono(void);
#ifdef X2V_CAPTURE_MODULE
extern void x2v_motion_imu_cb(uint64_t,const void*);
extern int x2v_motion_ibis_policy(int);
static uint64_t (*original_mode)(void*,int,int,const void*,int);
static void (*original_reevaluate)(void*,int);
static void (*original_mode_changed)(void*,int);
static void (*original_dispatch)(void*,const void*);
static void (*original_stream_state)(void*,int,int);
static int (*original_displacement)(const void*,void*);
static _Atomic int position_ready,position_requested,position_inflight;
static _Atomic unsigned capture_rate=60,last_stream_rate=60;
extern void x2v_motion_mode_cb(uint64_t,int);
extern void x2v_motion_request_cb(uint64_t,uint64_t,int,int,int,int,int,const void*);
extern void x2v_motion_packet_cb(uint64_t,const void*);
extern int x2v_motion_video_armed(void);
extern void x2v_motion_displacement_cb(uint64_t,const void*);
extern void x2v_motion_position_request_cb(uint64_t);
static int native_power_active(const void *self) {
    const unsigned char *state=self;int power;uintptr_t suspending;
    memcpy(&power,state+0xe4,sizeof power);memcpy(&suspending,state+0x148,sizeof suspending);
    return power==1&&!state[0x69]&&!suspending;
}
static int displacement_hook(const void *request,void *response) {
    int ok=original_displacement(request,response);
    atomic_store(&position_inflight,0);
    if(ok&&!atomic_load_explicit(&done,memory_order_acquire))
        x2v_motion_displacement_cb(mono(),response);
    return ok;
}
int x2v_motion_native_position_ready(void) { return atomic_load(&position_ready); }
int x2v_motion_native_position_busy(void) { return atomic_load(&position_inflight)||atomic_load(&position_requested); }
int x2v_motion_native_request_position(void) {
    if(!atomic_load(&position_ready)||atomic_load(&done)||atomic_load(&position_inflight))return 0;
    return !atomic_exchange(&position_requested,1);
}
static void stream_state_hook(void *self,int start,int frequency) {
    atomic_store_explicit(&control,(uintptr_t)self,memory_order_release);
    if(start&&!atomic_load_explicit(&done,memory_order_acquire)&&native_power_active(self))frequency=(int)atomic_load(&capture_rate);
    if(start&&!*((const unsigned char*)self+0xdb))atomic_store(&last_stream_rate,(unsigned)frequency);
    original_stream_state(self,start,frequency);
}
static uint64_t mode_hook(void *self,int force,int mode,const void *reason,int retry) {
    atomic_store_explicit(&control,(uintptr_t)self,memory_order_release);
    int requested=mode;
    const unsigned char *state=self;
    if (!atomic_load_explicit(&done,memory_order_acquire) && state[0xd9] && !state[0x69] && !state[0x1c1]) mode=x2v_motion_ibis_policy(mode);
    x2v_motion_request_cb(mono(),(uintptr_t)__builtin_return_address(0)-base,force,((const unsigned char*)self)[0x68],requested,mode,retry,reason);
    return original_mode(self,force,mode,reason,retry);
}
static void reevaluate_hook(void *self,int force) {
    atomic_store_explicit(&control,(uintptr_t)self,memory_order_release);
    original_reevaluate(self,force);
    if(atomic_load_explicit(&done,memory_order_acquire))return;
    const unsigned char *state=self;
    /* The stock reevaluator compares its photographic choice with the current
     * mode before calling setIbisMode. With Half already selected it returns
     * early, so a setter-only hook cannot enter video Active. Reconcile only
     * a native Half/Active state, with the user's stock IBIS preference on and
     * without a native forced mode. The stock setter still owns all readiness,
     * pending-request and power checks. No state bytes are written here. */
    int current=state[0x68];
    int power;uintptr_t suspending;
    memcpy(&power,state+0xe4,sizeof power);memcpy(&suspending,state+0x148,sizeof suspending);
    /* Stock EnterSuspend/EnterShutdown set PowerState::Suspend(2) BEFORE
     * reevaluation. Never promote their Normal(0) request back to video Half.
     * Keep native live-view teardown and pending suspend transitions intact. */
    if(!state[0xd9] || state[0x69] || state[0x1c1] || state[0xb8] || power!=1 || suspending ||
       (current!=0 && current!=1 && current!=2))return;
    int wanted=current==0&&x2v_motion_video_armed()?x2v_motion_ibis_policy(1):x2v_motion_ibis_policy(current);
    if(wanted!=current){const uint64_t empty_qstring[3]={0};x2v_motion_request_cb(mono(),0,0,current,wanted,wanted,0,empty_qstring);original_mode(self,0,wanted,empty_qstring,0);}
}
static void mode_changed_hook(void *self,int mode) {
    atomic_store_explicit(&control,(uintptr_t)self,memory_order_release);
    x2v_motion_mode_cb(mono(),mode);
    original_mode_changed(self,mode);
}
static void dispatch_hook(void *self,const void *data) {
    /* Only this proven native call site passes QByteArray.data()+5. Do not
     * read before an arbitrary ImuData from a Qt metacall or another caller. */
    if((uintptr_t)__builtin_return_address(0)==base+0x2fa994)
        x2v_motion_packet_cb(mono(),(const char*)data-5);
    original_dispatch(self,data);
}
#endif

static uint64_t mono(void) {
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC,&t);
    return (uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
static void signal_hook(void *self,const void *data) {
    atomic_store_explicit(&control,(uintptr_t)self,memory_order_release);
    uint64_t at=mono();
#ifdef X2V_CAPTURE_MODULE
    x2v_motion_imu_cb(at,data);
    original_signal(self,data);
    return;
#endif
    uint64_t n=atomic_fetch_add_explicit(&count,1,memory_order_relaxed);
    if (!n) atomic_store_explicit(&first_ns,at,memory_order_relaxed);
    atomic_store_explicit(&last_ns,at,memory_order_relaxed);
    uint64_t h=atomic_load_explicit(&head,memory_order_relaxed);
    if (!atomic_load_explicit(&done,memory_order_relaxed) && h-atomic_load_explicit(&tail,memory_order_acquire)<RING) {
        struct sample *s=&ring[h%RING];s->mono_ns=at;s->seq=n;
        memcpy(s->imu,data,24);
        atomic_store_explicit(&head,h+1,memory_order_release);
    } else if (!atomic_load_explicit(&done,memory_order_relaxed)) atomic_fetch_add_explicit(&lost,1,memory_order_relaxed);
    original_signal(self,data);
}
static void update_hook(void *self) {
    atomic_store_explicit(&control,(uintptr_t)self,memory_order_release);
#ifdef X2V_CAPTURE_MODULE
    /* One explicit diagnostic read, on the same Qt thread as stock reads.
     * readIbisDisplacement itself checks suspend/pending power transitions.
     * Its result handler only parses/logs; no SequenceResource is required. */
    if(!atomic_load(&done)&&atomic_exchange(&position_requested,0)&&native_power_active(self)&&
       !atomic_exchange(&position_inflight,1)) {
        void (*read_position)(void*)=(void*)(base+0x222e18);
        x2v_motion_position_request_cb(mono());
        read_position(self);
    }
    if(atomic_load_explicit(&done,memory_order_acquire) && *((const unsigned char*)self+0xdb) && atomic_load(&last_stream_rate)!=60) {
        atomic_store(&last_stream_rate,60);original_stream_state(self,0,0);return;
    }
#endif
    /* Native method runs on its owning Qt thread and retains native link,
     * suspend, request-in-flight and initialization checks. */
    if (rate && !atomic_load_explicit(&done,memory_order_acquire) && !*((const unsigned char*)self+0x69)
#ifdef X2V_CAPTURE_MODULE
        &&native_power_active(self)
#endif
        ) {
#ifdef X2V_CAPTURE_MODULE
        unsigned wanted=atomic_load(&capture_rate);
        if(*((const unsigned char*)self+0xdb) && atomic_load(&last_stream_rate)!=wanted) {
            /* The native API treats a repeated 'start' as a no-op. Stop once
             * before changing telemetry frequency; any automatic native start
             * is remapped by stream_state_hook to the desired frequency. */
            original_stream_state(self,0,0);return;
        }
#endif
        if (!*((const unsigned char*)self+0xdb)) {
            void (*start)(void*,int,int)=(void*)(base+0x21df58);
#ifdef X2V_CAPTURE_MODULE
            start(self,1,(int)wanted);
#else
            start(self,1,(int)rate);
#endif
        }
        atomic_store_explicit(&stream_started,1,memory_order_release);
    } else original_update(self);
}
static int image(struct dl_phdr_info *i,size_t n,void *opaque) {
    (void)n;(void)opaque;
    if (!i->dlpi_name || !i->dlpi_name[0] || !strcmp(i->dlpi_name,"/system/bin/camera-service")) {
        base=i->dlpi_addr;
        static const unsigned char expected[16]={0xd3,0xe1,0x71,0xed,0x09,0xf9,0x69,0x5b,0xf5,0xe9,0x95,0x11,0xca,0x1f,0xe3,0x7d};
        /* Check the loaded ELF identity once, without file hashing or I/O.
         * Common Qt prologues alone cannot identify a different firmware. */
        for(unsigned k=0;k<i->dlpi_phnum;k++)if(i->dlpi_phdr[k].p_type==PT_NOTE) {
            const unsigned char *p=(const unsigned char*)(base+i->dlpi_phdr[k].p_vaddr);
            size_t left=i->dlpi_phdr[k].p_memsz;
            while(left>=sizeof(ElfW(Nhdr))) {
                ElfW(Nhdr) note;memcpy(&note,p,sizeof note);
                size_t names=((size_t)note.n_namesz+3)&~(size_t)3,desc=((size_t)note.n_descsz+3)&~(size_t)3;
                size_t bytes=sizeof note+names+desc;if(bytes>left)break;
                if(note.n_type==NT_GNU_BUILD_ID&&note.n_namesz==4&&note.n_descsz==sizeof expected&&
                   !memcmp(p+sizeof note,"GNU",4)&&!memcmp(p+sizeof note+names,expected,sizeof expected))known_image=1;
                p+=bytes;left-=bytes;
            }
        }
        return 1;
    }
    return 0;
}
static void absolute_jump(unsigned char *p,uintptr_t dst) {
    uint32_t code[2]={0x58000050u,0xd61f0200u}; /* ldr x16,+8 ; br x16 */
    memcpy(p,code,8);memcpy(p+8,&dst,8);
}
static int hook(uintptr_t off,const unsigned char pin[16],void *replacement,void **saved) {
    unsigned char *entry=(void*)(base+off);
    if (memcmp(entry,pin,16)) return EINVAL;
    unsigned char *tr=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if (tr==MAP_FAILED) return errno;
    memcpy(tr,entry,16);absolute_jump(tr+16,(uintptr_t)entry+16);
    __builtin___clear_cache((char*)tr,(char*)tr+32);
    if (mprotect(tr,4096,PROT_READ|PROT_EXEC)) return errno;
    *saved=tr;
    void *page=(void*)((uintptr_t)entry&~(uintptr_t)4095);
    if (mprotect(page,4096,PROT_READ|PROT_WRITE|PROT_EXEC)) return errno;
    absolute_jump(entry,(uintptr_t)replacement);
    __builtin___clear_cache((char*)entry,(char*)entry+16);
    if (mprotect(page,4096,PROT_READ|PROT_EXEC)) return errno;
    return 0;
}
static int native_rate_patch(void) {
    /* Native updateImuState has a single mov w2,#60 immediately before its
     * tail call to setImuStreamState. Some native callers branch into that
     * function's basic blocks, so changing only its entry misses those calls.
     * Change just this rate constant in the temporary video process. */
    uint32_t *entry=(void*)(base+0x21a69c);
    if(*entry!=0x52800782u)return EINVAL;
    void *page=(void*)((uintptr_t)entry&~(uintptr_t)4095);
    if(mprotect(page,4096,PROT_READ|PROT_WRITE|PROT_EXEC))return errno;
    *entry=0x52800002u|(rate<<5);
    __builtin___clear_cache((char*)entry,(char*)entry+4);
    return mprotect(page,4096,PROT_READ|PROT_EXEC)?errno:0;
}
/* Qt 6's public invokeMethod implementation, no parameters beyond void return.
 * QueuedConnection prevents calls into the IBIS state machine from this worker. */
static int __attribute__((unused)) queue_update(void) {
    void *self=(void*)atomic_load_explicit(&control,memory_order_acquire);
    if (!self) return 0;
    int (*invoke)(void*,const char*,int,long,const void*const*,const char*const*,const void*const*)=(void*)(base+0x3e6f40);
    const void *args[1]={NULL},*types[1]={NULL};const char *names[1]={"void"};
    return invoke(self,"updateImuState",2,1,args,names,types);
}
#ifdef X2V_CAPTURE_MODULE
int x2v_motion_native_ready(void) { return atomic_load(&ready); }
unsigned x2v_motion_native_rate(void) { return atomic_load(&capture_rate); }
void x2v_motion_native_request_rate(unsigned hz) {
    if(hz==60||hz==100||hz==200||hz==250)atomic_store(&capture_rate,hz);
}
int x2v_motion_native_post(const char *slot) {
    void *self=(void*)atomic_load_explicit(&control,memory_order_acquire);
    if(!self || !atomic_load(&ready))return 0;
    int (*invoke)(void*,const char*,int,long,const void*const*,const char*const*,const void*const*)=(void*)(base+0x3e6f40);
    const void *args[1]={NULL},*types[1]={NULL};const char *names[1]={"void"};
    return invoke(self,slot,2,1,args,names,types);
}
void x2v_motion_native_release(void) {
    atomic_store(&capture_rate,60);
    atomic_store_explicit(&done,1,memory_order_release);
    x2v_motion_native_post("updateImuState");
    x2v_motion_native_post("updateIbisMode");
}
#endif
static int __attribute__((unused)) write_all(int fd,const void *p,size_t n) {
    const unsigned char *s=p;
    while(n) {ssize_t w=write(fd,s,n);if(w<0&&errno==EINTR)continue;if(w<=0)return -1;s+=w;n-=(size_t)w;}
    return 0;
}
#ifndef X2V_CAPTURE_MODULE
static void *worker(void *unused) {
    (void)unused;
    const char *path=getenv("X2V_IMU_PROBE_PATH");
    if (!path || path[0]!='/') return NULL;
    int fd=open(path,O_CREAT|O_EXCL|O_WRONLY|O_CLOEXEC,0644);
    if(fd<0){fprintf(stderr,"X2V_IMU probe open errno=%d\n",errno);return NULL;}
    fchmod(fd,0644);
    const unsigned char header[16]={'X','2','V','I','M','U','1',0,40,0,0,0,1,0,0,0};
    write_all(fd,header,sizeof header);
    uint64_t start=mono(),next_request=start;
    unsigned seconds=120;const char *dur=getenv("X2V_IMU_PROBE_SECONDS");if(dur)seconds=(unsigned)atoi(dur);
    if(seconds<5||seconds>1800)seconds=120;
    while(mono()-start<(uint64_t)seconds*1000000000ull) {
        uint64_t t=atomic_load_explicit(&tail,memory_order_relaxed),h=atomic_load_explicit(&head,memory_order_acquire);
        if(t<h) {
            size_t n=(size_t)(h-t);if(n>RING-t%RING)n=RING-t%RING;
            if(write_all(fd,&ring[t%RING],n*sizeof(struct sample)))break;
            atomic_store_explicit(&tail,t+n,memory_order_release);
        }
        uint64_t now=mono();
        if(rate && now>=next_request){queue_update();next_request=now+1000000000ull;}
        usleep(10000);
    }
    atomic_store_explicit(&done,1,memory_order_release);
    if(rate)queue_update();
    fsync(fd);close(fd);
    fprintf(stderr,"X2V_IMU probe finished count=%llu lost=%llu\n",(unsigned long long)atomic_load(&count),(unsigned long long)atomic_load(&lost));
    return NULL;
}
#endif
__attribute__((constructor)) static void init(void) {
#ifdef X2V_CAPTURE_MODULE
    const char *consent=getenv("X2V_MOTION_CAPTURE");
    if(!consent||strcmp(consent,"NATIVE_MOTION_20261117"))return;
#else
    const char *consent=getenv("X2V_IMU_PROBE");
    if(!consent||strcmp(consent,"NATIVE_IMU_20261117"))return;
#endif
    dl_iterate_phdr(image,NULL);if(!base)return;
    if(!known_image){fprintf(stderr,"X2V_MOTION firmware build mismatch; native hooks disabled\n");return;}
    fprintf(stderr,"X2V_MOTION firmware build matched 1.3.16.2\n");
    static const unsigned char signal_pin[16]={0xff,0x03,0x01,0xd1,0xfd,0x7b,0x02,0xa9,0xfd,0x83,0x00,0x91,0xf3,0x1b,0x00,0xf9};
    static const unsigned char update_pin[16]={0x08,0x14,0x40,0xb9,0x09,0x05,0x00,0x51,0x3f,0x0d,0x00,0x71,0x04,0x29,0x46,0x7a};
    const char *requested=getenv("X2V_IMU_PROBE_RATE");rate=requested?(unsigned)atoi(requested):0;
#ifdef X2V_CAPTURE_MODULE
    rate=60;
#endif
    if(rate && (rate<60||rate>250))return;
    int e=hook(0xe4c68,signal_pin,(void*)signal_hook,(void**)&original_signal);
    if(!e&&rate&&rate!=60)e=native_rate_patch();
    if(!e&&rate)e=hook(0x21a658,update_pin,(void*)update_hook,(void**)&original_update);
#ifdef X2V_CAPTURE_MODULE
    static const unsigned char mode_pin[16]={0xff,0xc3,0x03,0xd1,0xfd,0x7b,0x0a,0xa9,0xfd,0x83,0x02,0x91,0xfa,0x67,0x0b,0xa9};
    if(!e)e=hook(0x21b920,mode_pin,(void*)mode_hook,(void**)&original_mode);
    static const unsigned char reevaluate_pin[16]={0xff,0xc3,0x01,0xd1,0xfd,0x7b,0x04,0xa9,0xfd,0x03,0x01,0x91,0xf6,0x57,0x05,0xa9};
    if(!e)e=hook(0x21b078,reevaluate_pin,(void*)reevaluate_hook,(void**)&original_reevaluate);
    if(!e)e=hook(0xe4ad8,signal_pin,(void*)mode_changed_hook,(void**)&original_mode_changed);
    if(!e)e=hook(0x2ed968,signal_pin,(void*)dispatch_hook,(void**)&original_dispatch);
    static const unsigned char stream_pin[16]={0xff,0x43,0x02,0xd1,0xfd,0x7b,0x05,0xa9,0xfd,0x43,0x01,0x91,0xf7,0x33,0x00,0xf9};
    if(!e)e=hook(0x21df58,stream_pin,(void*)stream_state_hook,(void**)&original_stream_state);
    if(!e) {
        static const unsigned char read_pin[16]={0xff,0x83,0x01,0xd1,0xfd,0x7b,0x03,0xa9,0xfd,0xc3,0x00,0x91,0xf6,0x57,0x04,0xa9};
        static const unsigned char response_pin[16]={0xff,0x43,0x02,0xd1,0xfd,0x7b,0x06,0xa9,0xfd,0x83,0x01,0x91,0xf6,0x57,0x07,0xa9};
        int pe=memcmp((const void*)(base+0x222e18),read_pin,16)?EINVAL:
            hook(0x2f6690,response_pin,(void*)displacement_hook,(void**)&original_displacement);
        atomic_store(&position_ready,!pe);
        fprintf(stderr,"X2V_MOTION position diagnostic ready=%d error=%d\n",!pe,pe);
    }
#endif
    if(e){fprintf(stderr,"X2V_IMU hook refused errno=%d\n",e);return;}
    atomic_store(&ready,1);
#ifndef X2V_CAPTURE_MODULE
    pthread_t thread;e=pthread_create(&thread,NULL,worker,NULL);if(!e)pthread_detach(thread);
#endif
    fprintf(stderr,"X2V_IMU probe ready native_rate=%u error=%d\n",rate,e);
}
