/* Host replay: actual ring_put, harvest, retire and writer. Callback cadence
 * and pwrite stalls simulated, no camera, no write to the source MOV. */
#include <assert.h>
#include <dispatch/dispatch.h>
#include <unistd.h>
#include <stdatomic.h>
#include <fcntl.h>
#include <pthread.h>
#include <time.h>
#include <sys/mman.h>
#define RING_INFO "host-meminfo"
#define mlock(p,n) ((void)(p),(void)(n),0)
#include "ring.inc"
#include "stats.inc"
#define RING_FRAMES 64
#define DIO_MIN (1u<<20)
#define DIO_ALIGN 4096u
#define PRRF 48
struct ring_frame {uint64_t end; uint32_t size;};
struct mock_mov {int fd;};
static struct {
    uint8_t *ring;
    unsigned fr_count, fr_head;
    uint64_t ring_in,ring_out,qbytes_max;
    int mov_open,flushing,direct,dfd,writer_busy,quit;
    pthread_mutex_t mu;pthread_cond_t cv;
    struct mock_mov mov;
    struct ring_frame fr[RING_FRAMES];
    _Atomic unsigned harvested,written,lost,harv_ms_max,write_ms_max;
    _Atomic uint64_t bytes;
} S={.mu=PTHREAD_MUTEX_INITIALIZER,.cv=PTHREAD_COND_INITIALIZER,.mov={6},.mov_open=1,.direct=1,.dfd=7};
static struct prr_out {uint32_t alen,blen;int result;const uint8_t *a,*b;} feed[PRRF];
static dispatch_semaphore_t enc_jobs;
static unsigned next,checked,writes,indexed,peakOffered;
static _Atomic unsigned supplied,returned;
static int enc,held,stall,fail_direct;
static uint8_t *data;
static uint64_t blocked_at,end,written,largest_call,stall_bytes,stall_written;
static uint64_t now_ns(void){struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return t.tv_sec*1000000000ull+t.tv_nsec;}
static unsigned u32(const void *b,unsigned off){unsigned x;memcpy(&x,(char*)b+off,4);return x;}
static int sem_wait(dispatch_semaphore_t *s){dispatch_semaphore_wait(*s,DISPATCH_TIME_FOREVER);return 0;}
#define pthread_setname_np(a,b) ((void)0)
#define recorder_priority() ((void)0)
#define lose() abort()
#define x2v_writer_note(e) abort()
static int prr_enc_next(int *p,struct prr_out *out,int timeout){
    (void)p;(void)timeout;
    if(next==PRRF)pthread_exit(NULL);
    assert(next<atomic_load(&supplied));*out=feed[next++];return 0;
}
static void prr_enc_release(int *p,struct prr_out *out){
    (void)p;(void)out;atomic_fetch_add(&returned,1);
}
static int prr_mov_add_sample(struct mock_mov *m,uint32_t size){
    (void)m;assert(indexed<PRRF && size==feed[indexed].alen+feed[indexed].blen);
    indexed++;return 0;
}
static void note_ms(_Atomic unsigned *a,uint64_t t){
    unsigned d=(now_ns()-t)/1000000;
    if(d>atomic_load(a))atomic_store(a,d);
}
static void until(uint64_t t){
    for(;;){
        uint64_t now=now_ns();
        if(now>=t)break;
        usleep((useconds_t)((t-now+999)/1000));
    }
}
static ssize_t replay_write(int fd,const void *src,size_t n,off_t pos){
    assert(n && (uint64_t)pos+n<=end);
    if(fd==7){
        assert(!((pos|n|(uintptr_t)src)&4095));
        if(fail_direct){fail_direct=0;errno=EIO;return -1;}
    }
    /* A prefix may be rewritten exactly on a successful direct I/O fallback. */
    assert((uint64_t)pos==written || (fd==6 && pos==0 && written==4096));
    assert(memcmp(data+pos,src,n)==0);
    if(!held && (uint64_t)pos==blocked_at){
        held=1;
        until(now_ns()+stall*1000000ull);
        pthread_mutex_lock(&S.mu);
        stall_bytes=S.ring_in-S.ring_out;
        stall_written=S.ring_out;
        pthread_mutex_unlock(&S.mu);
    }
    assert(memcmp(data+pos,src,n)==0);
    if(n>largest_call)largest_call=n;
    written=pos+n;writes++;
    return (ssize_t)n;
}
#define pwrite replay_write
#include "actual.inc"
int main(int argc,char **argv){
    assert(argc==6);
    int fd=open(argv[1],O_RDONLY);
    assert(fd>=0);
    unsigned cap=(unsigned)atoi(argv[3]);
    stall=atoi(argv[4]);fail_direct=atoi(argv[5]);
    pressure_reset();
    missed_callback(22);missed_callback(13);missed_callback(16);
    assert(atomic_load(&first_miss)==13&&atomic_load(&last_miss)==22);
    pressure_reset();assert(!first_miss&&!last_miss);
    FILE *f=fopen(argv[2],"rb");assert(f);
    uint32_t sizes[PRRF];assert(fread(sizes,sizeof sizes,1,f)==1);fclose(f);
    end=36;
    for(unsigned i=0;i<PRRF;i++)end+=sizes[i];
    data=mmap(NULL,end,PROT_READ,MAP_PRIVATE,fd,0);
    assert(data!=MAP_FAILED);
    uint64_t off=36;
    for(unsigned i=0;i<PRRF;i++){
        uint32_t n=sizes[i],segment=i%3 ? n : n-597;
        feed[i]=(struct prr_out){segment,n-segment,0,data+off,data+off+segment};
        assert(!memcmp(feed[i].a+4,"prrf",4));
        off+=n;
    }
    /* Do not let a cold disk cache decide when the simulated producer wakes. */
    for(off=0;off<end;off+=4096)checked+=data[off];
    assert(checked>0);
    blocked_at=(36u+sizes[0])&~4095ull;
    f=fopen(RING_INFO,"w");assert(f);
    fprintf(f,"MemAvailable: %u kB\n",(X2V_RESERVE_MIB+cap)*1024);fclose(f);
    assert(!allocate_ring(&S.ring,1));
    assert(active_ring_bytes==((size_t)cap<<20));
    memset(S.ring,0,active_ring_bytes);
    ring_put(0,data,36);
    S.ring_in=36;
    enc_jobs=dispatch_semaphore_create(0);
    pthread_t harv,wr;
    assert(!pthread_create(&harv,NULL,harvest_thread,NULL));
    assert(!pthread_create(&wr,NULL,write_thread,NULL));
    uint64_t t=now_ns();
    for(unsigned i=0;i<PRRF;i++){
        until(t+(uint64_t)i*1000000000/30);
        unsigned behind=i-atomic_load(&returned);
        if(behind>peakOffered)peakOffered=behind;
        atomic_fetch_add(&supplied,1);
        dispatch_semaphore_signal(enc_jobs);
    }
    dispatch_semaphore_signal(enc_jobs);
    pthread_join(harv,NULL);
    pthread_mutex_lock(&S.mu);
    S.flushing=1;pthread_cond_broadcast(&S.cv);
    while(S.writer_busy||S.ring_out!=(end&~4095ull))pthread_cond_wait(&S.cv,&S.mu);
    S.quit=1;
    pthread_cond_broadcast(&S.cv);
    pthread_mutex_unlock(&S.mu);
    pthread_join(wr,NULL);
    assert(!ring_write(S.mov.fd,S.ring_out,S.ring_in));
    retire_frames(S.ring_in,0);
    assert(held && returned==PRRF && S.written==PRRF && S.harvested==PRRF && indexed==PRRF);
    assert(!S.lost&&!S.fr_count&&S.bytes==end-36&&written==end);
    assert(!fail_direct);
    printf("{\"capacity\":%u,\"delay\":%d,\"frames\":%u,\"bytes\":%llu,\"peak_bytes\":%llu,"
           "\"at_stall_bytes\":%llu,\"at_stall_written\":%llu,\"blocked\":%u,\"wait_ms\":%.2f,\"pending_at_arrival\":%u,\"largest_call\":%llu,"
           "\"write_ms\":%u,\"direct\":%d,\"stalled_offset\":%llu,\"start_ms\":%u}\n",
           cap,stall,S.written,(unsigned long long)written,(unsigned long long)S.qbytes_max,
           (unsigned long long)stall_bytes,(unsigned long long)stall_written,
           pressure.blocks,pressure.block_ns/1e6,peakOffered,(unsigned long long)largest_call,
           S.write_ms_max,S.direct,(unsigned long long)pressure.write_offset,offset_ms(t,pressure.write_at_ns));
    munmap(data,end);close(fd);free(S.ring);
    return 0;
}
