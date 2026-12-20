/* Private per-session output directory, one immutable set per serial. Readers
 * consume ready.json only after both images are ready and keep the old set
 * while Qt is loading the new one. No frame retirement in this experiment. */
#include "hdr_frame.h"
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>

static int send_bytes(int fd,const void *buf,size_t size) {
    const unsigned char *p=buf;
    while(size) {
        ssize_t n=write(fd,p,size);
        if(n<0 && errno==EINTR)continue;
        if(n<=0)return -1;
        p+=n;size-=(size_t)n;
    }
    return 0;
}

static int create(int dir,const char *name,const void *buf,size_t n,int ppm) {
    int fd=openat(dir,name,O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    if(fd<0)return -1;
    static const char header[]="P6\n972 728\n255\n";
    int bad=(ppm && send_bytes(fd,header,sizeof header-1)) || send_bytes(fd,buf,n);
    if(close(fd))bad=1;
    if(bad)unlinkat(dir,name,0);
    return bad?-1:0;
}

static int newer(int dir,unsigned serial) {
    int fd=openat(dir,"ready.json",O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(fd<0)return errno==ENOENT;
    const char lead[]="{\"schema\":1,\"serial\":";
    char buf[64];
    ssize_t n=read(fd,buf,sizeof buf);
    if(close(fd) || n<(ssize_t)sizeof lead+1 || memcmp(buf,lead,sizeof lead-1))return 0;
    unsigned seen=0;
    ssize_t i=sizeof lead-1;
    for(;i<n && buf[i]>='0' && buf[i]<='9';i++){
        if(seen>214748364u)return 0;
        seen=seen*10u+(unsigned)(buf[i]-'0');
    }
    return i<n && buf[i]==',' && seen>0 && seen<serial;
}

static int commit(int dir,const char *temp,const char *name,const char *info,size_t n) {
    if(create(dir,temp,info,n,0))return -1;
    if(!renameat(dir,temp,dir,name))return 0;
    unlinkat(dir,temp,0);return -1;
}

int hdr_publish(const char *path,unsigned serial,unsigned index,const struct hdr_frame *frame) {
    if(!path || !frame || (frame->ready!=1 && frame->ready!=2) ||
       !serial || serial>2147483647u || index>2147483647u)return -1;
    int dir=open(path,O_RDONLY|O_DIRECTORY|O_NOFOLLOW|O_CLOEXEC);
    if(dir<0)return -1;
    int gate=openat(dir,".frame-lock",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
    if(gate<0){close(dir);return -1;}
    char base[48]="",gain[48]="",sdr[48],hlg[48]="",packet[48],temp[48],info[1200];
    int rc=-1,ok=frame->ready==2;
    if(!newer(dir,serial))goto done;
    snprintf(packet,sizeof packet,"ready-%u.json",serial);
    snprintf(temp,sizeof temp,".ready-%u.tmp",serial);
    snprintf(sdr,sizeof sdr,"sdr-%u.ppm",serial);
    if(create(dir,sdr,frame->sdr,sizeof frame->sdr,1))goto done;
    if(ok) {
        snprintf(base,sizeof base,"base-%u.ppm",serial);
        snprintf(gain,sizeof gain,"gain-%u.ppm",serial);
        if(create(dir,base,frame->base,sizeof frame->base,1) ||
           create(dir,gain,frame->gain,sizeof frame->gain,1))goto done;
        if(frame->hlg) {
            snprintf(hlg,sizeof hlg,"hlg-%u.rgb10a2",serial);
            if(create(dir,hlg,frame->hlg,4u*HDR_N,0))goto done;
        }
    }
    int n=snprintf(info,sizeof info,
        "{\"schema\":1,\"serial\":%u,\"frameIndex\":%u,\"width\":%d,\"height\":%d,"
        "\"hdrReady\":%s,\"base\":\"%s\",\"gain\":\"%s\",\"sdr\":\"%s\",\"hlg\":\"%s\","
        "\"basePrimaries\":\"P3-D65\",\"baseGamma\":2.2,\"gainmapGamma\":1,"
        "\"minimumGainmapValue\":0,\"maximumGainmapValue\":4,\"epsilonBase\":0,"
        "\"epsilonTarget\":0,\"capacityMin\":0,\"capacityMax\":4,"
        "\"hlgPrimaries\":\"BT.2020\",\"hlgHeadroomX10000\":%d,"
        "\"repairs\":%u,\"aboveWhite\":%u,\"limited\":%u,\"negativeP3\":%u,"
        "\"faded\":%u,\"fullyClipped\":%u}\n",serial,index,HDR_W,HDR_H,
        ok?"true":"false",base,gain,sdr,hlg,
        ok && frame->hlg?(int)(frame->h*10000.f+.5f):-1,
        frame->repairs,frame->above_white,frame->gain_limited,frame->negative_p3,frame->faded,frame->fully_clipped);
    if(n<=0 || n>=(int)sizeof info)goto done;
    if(commit(dir,temp,packet,info,(size_t)n))goto done;
    rc=commit(dir,temp,"ready.json",info,(size_t)n);
done:
    close(gate);unlinkat(dir,".frame-lock",0);close(dir);
    return rc;
}
