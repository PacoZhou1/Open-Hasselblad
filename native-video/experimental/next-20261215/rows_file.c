/* Bounded memory Auto6 transport. No device or path operations. */
#define _FILE_OFFSET_BITS 64
#define _POSIX_C_SOURCE 200809L
#include "auto6.h"
#include <unistd.h>
#include <stdint.h>
#include <stdlib.h>
#include <errno.h>
#include <sys/stat.h>
#include <limits.h>
#include <string.h>

#include "rows_file.h"
struct stream {
    const layout *p;
    uint16_t *scratch;
    unsigned next;
};
_Static_assert(sizeof(off_t)>=8,"large files required");
static int exact(int fd,uint8_t *dst,uint64_t at,size_t n,int store) {
    while (n) {
        ssize_t r=store ? pwrite(fd,dst,n,(off_t)at) : pread(fd,dst,n,(off_t)at);
        if (r<0 && errno==EINTR) continue;
        if (r<=0) return -1;
        dst+=r;at+=(size_t)r;n-=(size_t)r;
    }
    return 0;
}
static const uint16_t *fetch(void *ctx,unsigned i,unsigned row) {
    struct stream *s=ctx;
    const layout *p=s->p;
    if (i>=6 || row>=p->h) return NULL;
    uint16_t *out=s->scratch+i*p->w;
    uint64_t offset=p->offset[i]+2ull*p->stride*row;
    if(exact(p->fd[i],(uint8_t *)out,offset,2u*p->w,0))return NULL;
    return out;
}
static int put(void *ctx,unsigned y,const uint16_t *pixels,size_t n) {
    struct stream *s=ctx;
    const layout *p=s->p;
    if (y!=s->next || y>=2*(p->h-1) || n!=4*(p->w-1))return -1;
    s->next+=2;
    return exact(p->fd[6],(uint8_t *)pixels,p->offset[6]+4ull*y*(p->w-1),n*2,1);
}
int x2v_auto6_fd(const layout *p) {
    if(!p || p->w<4 || p->h<4 || p->w>32768 || p->h>32768 ||
       p->stride<p->w || p->stride>65536 || ((p->w|p->h)&1))return -10;
    struct stat st[7];
    for(unsigned i=0;i<7;i++){
        if(fstat(p->fd[i],&st[i]) || !S_ISREG(st[i].st_mode) || st[i].st_size<0)return -11;
        for(unsigned j=0;j<i;j++)
            if(st[i].st_dev==st[j].st_dev && st[i].st_ino==st[j].st_ino)return -12;
        uint64_t bytes=i==6 ? 8ull*(p->w-1)*(p->h-1) : 2ull*((uint64_t)p->stride*(p->h-1)+p->w);
        if(p->offset[i] > (uint64_t)st[i].st_size ||
           bytes > (uint64_t)st[i].st_size-p->offset[i])return -13;
    }
    struct stream s={p,calloc(6*p->w,sizeof(uint16_t)),0};
    if(!s.scratch)return -14;
    struct x2v_auto6 src={p->w,p->h,{0},p->dx,-1,&s,fetch,put};
    memcpy(src.plane,p->phase,4);
    int rc=x2v_auto6_merge(&src);
    free(s.scratch);
    if (!rc && s.next!=2*(p->h-1))return -15;
    return rc;
}
