/* Unique clip reservation on the same mounted volume. Only creates an empty
 * staging directory. The supervisor owns admission and all record commands. */
#define _GNU_SOURCE
#include <errno.h>
#include "../prores-raw-encoder/android_errno.h"
#include <fcntl.h>
#include <time.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#ifndef X2V_HOST
#define CLIPS "/mnt/media_rw/ssd/X2V_RAW"
#else
#define CLIPS "clips"
#endif
static int folder(int fd,const char *name) {
    return openat(fd,name,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_DIRECTORY);
}

static int reserve(int root,int stage,int meta,const char *stamp) {
    char id[80],movie[88],side[88];
    for (int i=0;i<1000;++i) {
        if(i)snprintf(id,sizeof id,"X2V_PRR_%s_%d",stamp,i);
        else snprintf(id,sizeof id,"X2V_PRR_%s",stamp);
        snprintf(movie,sizeof movie,"%s.mov",id);
        snprintf(side,sizeof side,"%s.json",id);
        if(faccessat(root,movie,F_OK,0)==0)continue;
        if(errno!=ENOENT)return 1;
        if(faccessat(meta,side,F_OK,0)==0)continue;
        if(errno!=ENOENT)return 1;
        if(mkdirat(stage,id,0700)) {
            if(errno==EEXIST)continue;
            return 1;
        }
        return printf(CLIPS "/.x2v-staging/%s\n",id)<0?1:0;
    }
    return 1;
}
int main(int argc,char **argv,char **env) {
    (void)argv;(void)env;
    if(argc!=1)return 2;
    time_t t=time(NULL);
    struct tm tm;
    char stamp[40];
    if(t<=0||!localtime_r(&t,&tm)||
       strftime(stamp,sizeof stamp,"%Y%m%d_%H%M%S",&tm)!=15)return 2;
#ifdef X2V_HOST
    strcpy(stamp,"20261215_020000");
#endif
    int root=folder(AT_FDCWD,CLIPS);
    if(root<0)return 1;
    int stage=folder(root,".x2v-staging"),meta=folder(root,".x2v-meta");
    int rc=1;
    if(stage>=0 && meta>=0)rc=reserve(root,stage,meta,stamp);
    if(stage>=0)close(stage);
    if(meta>=0)close(meta);
    close(root);
    return rc;
}
