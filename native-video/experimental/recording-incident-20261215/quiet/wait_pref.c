/* Bounded read-only wait for the video AF preference daemon. */
#include <unistd.h>
#include <fcntl.h>
#include <errno.h>
#ifdef X2V_ANDROID
#undef errno
extern int *__errno(void);
#define errno (*__errno())
#endif
#include <string.h>
#include <stdint.h>
#include <time.h>
#ifndef QROOT
#define QROOT "/tmp/x2v-live/"
#endif
static int same(const char *path,const char *match) {
    char data[128];
    int f=open(path,O_RDONLY|O_CLOEXEC|O_NOFOLLOW|O_NONBLOCK);
    if(f<0)return errno==ENOENT && !*match;
    ssize_t n=read(f,data,sizeof data-1);
    close(f);
    if(n<=0)return 0;
    data[n]=0;
    data[strcspn(data," \r\n\t")]=0;
    return !strcmp(data,match);
}
static int64_t tick(void) {
    struct timespec ts;
    if(clock_gettime(CLOCK_MONOTONIC,&ts))return -1;
    return (int64_t)ts.tv_sec*1000+ts.tv_nsec/1000000;
}
int main(int n,char **v,char **env) {
    (void)env;
    if(n!=4 || !*v[1] || !*v[2] || strlen(v[2])!=36 || strlen(v[3])>64)return 4;
    const pid_t parent=getppid();
    int64_t begin=tick();
    if(begin<0)return 2;
    for (;;) {
        int64_t now=tick();
        if(now<begin || now-begin>=6000 || getppid()!=parent)return 0;
        if(!same(QROOT "vot-pref-generation",v[2]) || !same(QROOT "service.pid",v[1]) ||
           !same(QROOT "session","up") || !same(QROOT "vot-pref-request",v[3]) ||
           !access(QROOT "video-afc.stop",F_OK)) return 0;
        struct timespec interval={0,65000000};
        if(nanosleep(&interval,NULL) && errno!=EINTR)return 2;
    }
}
