#define _GNU_SOURCE 1
#include <stdatomic.h>
#include <stdint.h>
#include <stddef.h>
#include <fcntl.h>
#include <unistd.h>
#include <string.h>
#include <stdlib.h>
#include <stdio.h>
#include <dlfcn.h>
#include "policy.h"
#include "scope.h"
/* Loaded only into an exactly paired owned 24/25/30 fps source ahead of its existing AB library.
 * No AF method, lens command, sensor setup, or image buffer is modified. */
extern void *__loader_dlsym(void *,const char *,const void *);
extern int x2v_target_parser_class(void *);
typedef int (*stream_fn)(void *,void *,void *,void *);
static _Atomic uintptr_t next_start,next_stop;
static _Atomic uintptr_t started_engine, retained_engine;
static _Atomic unsigned logged;
/* Use an address local to this DSO for RTLD_NEXT. A public interposed symbol
 * can resolve to the preceding AB wrapper and would recurse back into us. */
__attribute__((noinline,used)) static void loader_anchor(void) {}
static int file_is_up(void) {
    char b[4]={0}; int fd=open("/tmp/x2v-live/session",O_RDONLY|O_CLOEXEC);
    if(fd<0)return 0;
    ssize_t n=read(fd,b,3);close(fd);
    return n>=2 && b[0]=='u' && b[1]=='p' && (n==2 || b[2]=='\n' || b[2]=='\0');
}
static int allow_stop(void) { return access("/tmp/x2v-live/mf-ml-allow-stop",F_OK)==0; }
static int target_video(void) {
    const char *g=getenv("X2V_OWNED_RAW_GRAPH"),*a=getenv("X2V_SOURCE_ADAPTER");
    return x2v_rate_pair(g,a) && file_is_up();
}
static int primary_child(void *engine,const void *name) {
    return engine && name && !strcmp((const char*)name,"liveview_ml") && x2v_target_parser_class(engine)==1;
}
static stream_fn resolve(_Atomic uintptr_t *slot,const char *name,const void *caller) {
    uintptr_t q=atomic_load_explicit(slot,memory_order_acquire);
    if(!q){void *p=__loader_dlsym(RTLD_NEXT,name,caller);memcpy(&q,&p,sizeof q);if(q)atomic_store_explicit(slot,q,memory_order_release);}
    stream_fn f;memcpy(&f,&q,sizeof f);return f;
}
static void trace(const char *kind,void *engine,int matched,int rc) {
    unsigned n=atomic_fetch_add(&logged,1);
    if(n<64)fprintf(stderr,"X2V_MF_CHILD %s engine=%p matched=%d rc=%d\n",kind,engine,matched,rc);
}
int cam_cap_eng_stop_stream(void *engine,void *a,void *b,void *c) {
    stream_fn next=resolve(&next_stop,"cam_cap_eng_stop_stream",(void*)&loader_anchor);
    if(!next)return -1003;
    int child=primary_child(engine,a), scope=child && target_video();
    int matched=atomic_load(&started_engine)==(uintptr_t)engine;
    if(x2v_policy_stop(scope,child,matched,scope && allow_stop())==X2V_HOLD){
        atomic_store(&retained_engine,(uintptr_t)engine);trace("hold_stop",engine,matched,0);return 0;
    }
    int rc=next(engine,a,b,c);
    if(child && !rc){
        uintptr_t expected=(uintptr_t)engine;
        atomic_compare_exchange_strong(&started_engine,&expected,0);
        expected=(uintptr_t)engine;
        atomic_compare_exchange_strong(&retained_engine,&expected,0);
        trace("forward_stop",engine,matched,rc);
    }
    return rc;
}
int cam_cap_eng_start_stream(void *engine,void *a,void *b,void *c) {
    stream_fn next=resolve(&next_start,"cam_cap_eng_start_stream",(void*)&loader_anchor);
    if(!next)return -1003;
    int child=primary_child(engine,a), scope=child && target_video();
    int matched=atomic_load(&retained_engine)==(uintptr_t)engine;
    if(x2v_policy_start(scope,child,matched,scope && allow_stop())==X2V_HOLD){trace("reuse_start",engine,matched,0);return 0;}
    int rc=next(engine,a,b,c);
    if(child && !rc)atomic_store(&started_engine,(uintptr_t)engine);
    if(child)trace("forward_start",engine,matched,rc);
    return rc;
}
