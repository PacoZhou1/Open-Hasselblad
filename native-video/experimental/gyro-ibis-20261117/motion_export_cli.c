#define _POSIX_C_SOURCE 200809L
#include "motion_export.h"
#include <stdio.h>
#include <stdlib.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <sys/stat.h>
int main(int argc,char **argv) {
    if(argc!=7)return 2;
    int imu=open(argv[1],O_RDONLY),frames=open(argv[2],O_RDONLY);
    if(imu<0||frames<0)return 3;
    struct stat st;if(fstat(frames,&st)||st.st_size<16 || (st.st_size-16)%sizeof(struct video_sample))return 4;
    size_t n=(size_t)(st.st_size-16)/sizeof(struct video_sample);
    struct video_sample *f=calloc(n+1,sizeof *f);if(!f)return 5;
    if(pread(frames,f,n*sizeof *f,16)!=(ssize_t)(n*sizeof *f))return 6;
    FILE *g=fopen(argv[3],"w");if(!g)return 7;
    fputs("GYROFLOW IMU LOG\nversion,1.3\nid,X2V_HOST_EXPORT_TEST\norientation,XYZ\ntscale,0.000000001\ngscale,1\nascale,1\nt,gx,gy,gz,ax,ay,az\n",g);
    struct motion_export_info i;
    int e=x2v_motion_export(g,imu,f,n,(unsigned)atoi(argv[4]),(unsigned)atoi(argv[5]),&i);
    fclose(g);close(imu);close(frames);free(f);
    FILE *j=fopen(argv[6],"w");if(!j)return 8;
    fprintf(j,"{\"error\":%d,\"exported\":%llu,\"interpolated\":%llu,\"clock_verified\":%d,\"cadence_verified\":%d,\"start_covered\":%d,\"end_covered\":%d,\"epoch_ns\":%llu,\"receiver_offset_ns\":%lld,\"receiver_jitter_ns\":%llu,\"time_map\":\"%s\"}\n",e,(unsigned long long)i.exported,(unsigned long long)i.interpolated,i.clock_verified,i.source_cadence_verified,i.start_covered,i.end_covered,(unsigned long long)i.epoch_ns,(long long)i.receiver_offset_ns,(unsigned long long)i.receiver_jitter_ns,x2v_motion_time_map(&i));
    fclose(j);return 0;
}
