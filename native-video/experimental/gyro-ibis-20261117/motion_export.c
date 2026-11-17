#define _POSIX_C_SOURCE 200809L
#include "motion_export.h"
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <math.h>
#include <errno.h>

static int compare_i64(const void *a,const void *b) {
    int64_t x=*(const int64_t*)a,y=*(const int64_t*)b;return (x>y)-(x<y);
}
const char *x2v_motion_time_map(const struct motion_export_info *i) {
    if(i->clock_verified)return "V4L2 MONOTONIC frame witnesses; piecewise native source time to MOV PTS";
    if(i->source_cadence_verified)return "native frame cadence; clock offset estimated from receiver lower envelope; optical sync required";
    return "callback receive times relative to first accepted frame; optical sync required";
}
static void mapped_sample(const struct imu_sample *s,const struct video_sample *f,
                          size_t nf,unsigned fps,const struct motion_export_info *i,
                          double *relative,double v[6],size_t *segment) {
    double rate_scale=1;
    *relative=(double)((int64_t)s->ns-(int64_t)i->epoch_ns);
    if((i->clock_verified||i->source_cadence_verified) && nf>1) {
        int64_t source_ns=(int64_t)s->ns-i->receiver_offset_ns;
        while(*segment+1<nf && source_ns>=(int64_t)(f[*segment+1].source_us*1000ull))(*segment)++;
        size_t lo=*segment<nf-1?*segment:nf-2;
        double dt=(double)(f[lo+1].source_us-f[lo].source_us)*1000.0,tick=1e9/fps;
        *relative=(double)lo*tick+((double)(source_ns-(int64_t)(f[lo].source_us*1000ull)))*tick/dt;
        /* This change of time variable preserves the integral of gyro rate,
         * including a real gap between accepted video frames. */
        rate_scale=dt/tick;
    }
    for(unsigned k=0;k<6;k++)v[k]=s->v[k]*(k<3?rate_scale:1.0);
}
static void row(FILE *g,double t,const double v[6],struct motion_export_info *info,int boundary) {
    fprintf(g,"%.0f,%.10g,%.10g,%.10g,%.10g,%.10g,%.10g\n",t,v[0],v[1],v[2],v[3],v[4],v[5]);
    info->exported++;info->interpolated+=(unsigned)boundary;
}
static void boundary(FILE *g,double t,double prev_t,const double prev[6],double next_t,
                     const double next[6],struct motion_export_info *info) {
    double v[6],alpha=(t-prev_t)/(next_t-prev_t);
    for(unsigned k=0;k<6;k++)v[k]=prev[k]+alpha*(next[k]-prev[k]);
    row(g,t,v,info,1);
}
int x2v_motion_export(FILE *g,int imu_fd,const struct video_sample *f,size_t nf,
                      unsigned fps,unsigned written,struct motion_export_info *info) {
    memset(info,0,sizeof *info);
    if(!nf||!written||nf!=written||!fps)return ENODATA;
    int ordered=1,clock_ok=1;
    int64_t *offset=malloc(nf*sizeof *offset);if(!offset)return ENOMEM;
    for(size_t k=0;k<nf;k++) {
        if(f[k].index!=k || !f[k].source_us || (k && (f[k].source_us<=f[k-1].source_us || f[k].ns<=f[k-1].ns)))ordered=0;
        if(!f[k].clock_matched || (f[k].flags&0xe000u)!=0x2000u)clock_ok=0;
        offset[k]=(int64_t)f[k].ns-(int64_t)(f[k].source_us*1000ull);
        if(offset[k]<-1000000ll)clock_ok=0;
    }
    if(!ordered){free(offset);return EILSEQ;}
    qsort(offset,nf,sizeof *offset,compare_i64);
    info->receiver_jitter_ns=(uint64_t)(offset[(nf-1)*95/100]-offset[(nf-1)*5/100]);
    info->receiver_offset_ns=offset[(nf-1)*5/100];free(offset);
    info->clock_verified=clock_ok;
    if(nf>=3) {
        double ratio=(double)(f[nf-1].source_us-f[0].source_us)*1000.0/(double)(f[nf-1].ns-f[0].ns);
        info->source_cadence_verified=ratio>.97 && ratio<1.03;
    }
    if(clock_ok)info->receiver_offset_ns=0;
    info->epoch_ns=info->clock_verified||info->source_cadence_verified?
        (uint64_t)((int64_t)(f[0].source_us*1000ull)+info->receiver_offset_ns):f[0].ns;
    const double end=(double)written*1e9/fps;
    double prev_t=0,prev[6]={0};int have_prev=0;size_t segment=0;
    struct imu_sample s;off_t pos=16;uint64_t last_ns=0;ssize_t bytes;
    while((bytes=pread(imu_fd,&s,sizeof s,pos))==(ssize_t)sizeof s) {
        pos+=sizeof s;
        int valid=1;for(unsigned k=0;k<6;k++)if(!isfinite(s.v[k]))valid=0;
        if(!valid || (last_ns && s.ns<=last_ns))continue;last_ns=s.ns;
        double t,v[6];mapped_sample(&s,f,nf,fps,info,&t,v,&segment);
        if(have_prev && !info->start_covered && prev_t<=0 && t>=0) {
            if(t==prev_t)row(g,0,v,info,0);else boundary(g,0,prev_t,prev,t,v,info);
            info->start_covered=1;
        }
        if(t>0 && t<end)row(g,t,v,info,0);
        if(have_prev && prev_t<end && t>=end) {
            boundary(g,end,prev_t,prev,t,v,info);info->end_covered=1;break;
        }
        prev_t=t;memcpy(prev,v,sizeof prev);have_prev=1;
    }
    if(ferror(g))return EIO;
    if(bytes<0)return errno;
    if(bytes>0 && bytes!=(ssize_t)sizeof s)return EIO;
    /* Original samples and the entire pre/post-roll remain unchanged in
     * motion.imu. Only GCSV is clipped, with measured-neighbour interpolation
     * at t=0 and the video endpoint. Gyroflow normalizes GCSV's first time to
     * zero; exporting negative pre-roll would otherwise add a false 2s delay. */
    return info->start_covered&&info->end_covered?0:ENODATA;
}
