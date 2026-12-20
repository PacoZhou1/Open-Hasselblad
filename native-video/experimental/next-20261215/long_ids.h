/* QA receiver only. 4096 unmodified detailed records, then native id and
 * source timestamp only. The existing reservation supplies a unique index
 * and in_flight is drained before serialization. No I/O, extra locks, heap,
 * controller threads or per-frame scheduling on the capture path. */
#ifndef X2V_LONG_SOURCE_QA
#define X2V_LONG_SOURCE_QA
#include <stdint.h>
#include <stdio.h>
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
_Static_assert(X2V_FE_CAPACITY==4096u,"QA detailed prefix");
enum { X2V_SOURCE_LIMIT=92160u, X2V_SOURCE_TAIL=X2V_SOURCE_LIMIT-X2V_FE_CAPACITY };
struct x2v_tail {
    uint64_t us[X2V_SOURCE_TAIL];
    uint32_t id[X2V_SOURCE_TAIL];
};
static struct x2v_tail xtail;
_Static_assert(sizeof xtail==1056768u,"QA budget");
static inline void x2v_tail_push(uint64_t index,uint32_t id,uint64_t us,int shape){
    uint64_t i=index-X2V_FE_CAPACITY;
    if(i<X2V_SOURCE_TAIL){
        xtail.us[i]=shape?us:0;
        xtail.id[i]=id;
    }
}
static int x2v_block(int fd,const void *ptr,size_t n) {
    const char *p=(const char *)ptr;
    while(n){
        ssize_t sent=write(fd,p,n);
        if(sent<0&&errno==EINTR)continue;
        if(sent<=0)return -1;
        p+=sent;n-=(size_t)sent;
    }
    return 0;
}
/* Prefix bound by process, clip, clip-start and recording interval.
 * Never replace a good receipt with a partial block. Never report frame
 * continuity for an over-limit take. No stale file can count as the proof. */
static int x2v_tail_finish(const char *path,uint64_t n,unsigned pid,unsigned clip,
                           uint64_t start,uint64_t on,uint64_t off) {
    if(n<=X2V_FE_CAPACITY)return 0;
    if(n>X2V_SOURCE_LIMIT)return -2;
    char tmp[1024];
    int len=snprintf(tmp,sizeof tmp,"%s.%u.%u.part",path,pid,clip);
    if(len<0||(size_t)len>=sizeof tmp)return -1;
    int fd=open(tmp,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC,0600);
    if(fd<0)return -1;
    uint64_t header[]={UINT64_C(0x3130444947353258),pid,clip,start,on,off,
                       X2V_FE_CAPACITY,n}; /* X25GID01, LE64 */
    size_t count=(size_t)(n-X2V_FE_CAPACITY);
    int error=x2v_block(fd,header,sizeof header) ||
              x2v_block(fd,xtail.us,count*sizeof(uint64_t)) ||
              x2v_block(fd,xtail.id,count*sizeof(uint32_t));
    if(close(fd))error=1;
    if(!error&&!rename(tmp,path))return 1;
    unlink(tmp);return -1;
}
#endif
