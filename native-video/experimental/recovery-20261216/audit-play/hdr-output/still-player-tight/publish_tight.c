/* Single private lease. This file never opens a B5 SDR bank. */
#include "hdr_frame.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <sys/stat.h>
#include <sys/statvfs.h>
#include <unistd.h>

enum { RESERVE=8u<<20 };
static const char header[]="P6\n972 728\n255\n";
static int fits(int fd,unsigned images,unsigned manifest) {
    struct statvfs v;
    if(fstatvfs(fd,&v))return 0;
    uint64_t b=v.f_frsize;
    if(b<512u||b>65536u||!v.f_blocks||v.f_bavail>v.f_blocks)return 0;
    uint64_t pages=(HDR_N*3u+sizeof header-1+b-1)/b;
    return v.f_bavail>=(RESERVE+b-1)/b+pages*images+manifest*((1024+b-1)/b);
}

static int put(int fd,const void *data,size_t n) {
    const uint8_t *p=data;
    while(n){
        ssize_t w=write(fd,p,n);
        if(w<0 && errno==EINTR)continue;
        if(w<=0)return -1;
        n-=(size_t)w;p+=w;
    }
    return 0;
}
static int save(int dir,const char *name,const void *bytes,size_t n,int ppm) {
    int fd=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    if(fd<0)return -1;
    int bad=(ppm&&put(fd,header,sizeof header-1))||put(fd,bytes,n);
    if(close(fd))bad=1;
    return bad?-1:0;
}

int hdr_publish(const char *path,unsigned serial,unsigned index,const struct hdr_frame *f,
                const char *source,unsigned generation) {
    if(!path||!source||!serial||!generation||!f||f->ready!=2)return -1;
    if(mkdir(path,0700))return -1;
    int dir=open(path,O_RDONLY|O_DIRECTORY|O_CLOEXEC|O_NOFOLLOW);
    if(dir<0){(void)rmdir(path);return -1;}
    int rc=-1;
    char base[48],gain[48],packet[48],text[1024];
    snprintf(packet,sizeof packet,"ready-%u.json",serial);
    snprintf(base,sizeof base,"base-%u.ppm",serial);
    snprintf(gain,sizeof gain,"gain-%u.ppm",serial);
    int n=snprintf(text,sizeof text,
        "{\"schema\":1,\"serial\":%u,\"frameIndex\":%u,\"source\":\"%s\",\"generation\":%u,"
        "\"width\":972,\"height\":728,\"hdrReady\":true,\"base\":\"%s\",\"gain\":\"%s\","
        "\"sdr\":\"\",\"sdrVia\":\"B5\",\"basePrimaries\":\"P3-D65\",\"baseGamma\":2.2,"
        "\"gainmapGamma\":1,\"minimumGainmapValue\":0,\"maximumGainmapValue\":4,"
        "\"epsilonBase\":0,\"epsilonTarget\":0,\"capacityMin\":0,\"capacityMax\":4,"
        "\"repairs\":%u,\"aboveWhite\":%u,\"limited\":%u,\"negativeP3\":%u,"
        "\"faded\":%u,\"fullyClipped\":%u}\n",serial,index,source,generation,base,gain,
        f->repairs,f->above_white,f->gain_limited,f->negative_p3,f->faded,f->fully_clipped);
    if(n<=0||n>=(int)sizeof text||!fits(dir,2,1))goto done;
    if(save(dir,base,f->base,sizeof f->base,1)||!fits(dir,1,1))goto done;
    if(save(dir,gain,f->gain,sizeof f->gain,1)||!fits(dir,0,1))goto done;
    if(save(dir,".ready",text,(size_t)n,0)||!fits(dir,0,0))goto done;
    if(renameat(dir,".ready",dir,packet))goto done;
    rc=0;
done:
    if(rc){
        (void)unlinkat(dir,".ready",0);(void)unlinkat(dir,base,0);(void)unlinkat(dir,gain,0);
    }
    (void)close(dir);
    if(rc)(void)rmdir(path);
    return rc;
}
