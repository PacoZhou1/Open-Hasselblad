#define _GNU_SOURCE 1
#include <stdint.h>
#include <stddef.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdatomic.h>
#ifndef CAPTURE_ENTRY_HOST_TEST
#include <link.h>
#include <sys/mman.h>
#include <errno.h>
#endif
/* Public still request boundary, before the stock QtConcurrent task exists.
 * A doStartCapture error is NOT safe: its watcher calls qFatal for any error.
 * This module never converts a rejected still into a video recording request. */
struct native_qstring { uint64_t words[3]; };
struct native_qvariant { uint64_t words[4]; };
_Static_assert(sizeof(struct native_qstring)==24,"pinned Qt6 QString ABI");
_Static_assert(sizeof(struct native_qvariant)==32,"pinned Qt6 QVariant ABI");
typedef void (*capture_fn)(void*,int,bool,int,const void*);
typedef void (*result_fn)(void*,int,const void*,const void*);
static capture_fn original_capture;
static result_fn native_result;
static uintptr_t base;
extern int x2v_session_guard(void) __attribute__((weak));
static _Atomic unsigned rejected;
static int scope_values(const char *consent,const char *graph,const char *adapter,const char *resident) {
    if(!consent||strcmp(consent,"OWNED_RAW_STILL_REJECT_20261117C")||!graph||!adapter||!resident)return 0;
    return (!strcmp(graph,"mode21-c24")&&!strcmp(adapter,"mode21-c-24fps")&&!strcmp(resident,"GROUP13_MODE21C24_PRR_RESIDENT_V1")) ||
           (!strcmp(graph,"mode21-c25")&&!strcmp(adapter,"mode21-c-25fps")&&!strcmp(resident,"GROUP13_MODE21C25_PRR_AF_V1")) ||
           (!strcmp(graph,"mode21-d30")&&!strcmp(adapter,"mode21-d-30fps")&&!strcmp(resident,"GROUP13_MODE21D30_PRR_AF_V1"));
}
static int owned_source(void) {
    return scope_values(getenv("X2V_CAPTURE_ENTRY_GUARD"),getenv("X2V_OWNED_RAW_GRAPH"),getenv("X2V_SOURCE_ADAPTER"),getenv("X2V_RESIDENT"));
}
static int raw_graph_active(const void *self) {
    if(!owned_source() || !x2v_session_guard || !self)return 0;
    const unsigned char *priv=NULL;
    memcpy(&priv,(const unsigned char*)self+0x50,sizeof priv);
    /* Verified public->private and currentStreamGroup offsets in 1.3.16.2.
     * Group 0/Max during normal photo prewarm must pass unchanged.
     * Release only relinquishes graph ownership; it does not remove group13.
     * Protect queued still requests until native teardown actually changes it. */
    return priv && priv[0x50]==13;
}
static void capture_entry(void *self,int group,bool option,int format,const void *notification_shared) {
    if(!raw_graph_active(self)){original_capture(self,group,option,format,notification_shared);return;}
    void *notification=NULL;
    if(notification_shared)memcpy(&notification,notification_shared,sizeof notification);
    unsigned n=atomic_fetch_add_explicit(&rejected,1,memory_order_relaxed)+1;
    fprintf(stderr,"X2V_CAPTURE_ENTRY reject n=%u group=%d option=%d format=%d caller=0x%lx notification=%p\n",n,group,(int)option,format,(unsigned long)((uintptr_t)__builtin_return_address(0)-base),notification);
    if(!notification)return;
    /* Exact empty values emitted by stock callback 0x2741c4..0x2741fc.
     * QVariant's tag=2 means invalid/null. Native setResult copies both values,
     * sends the normal error reply, then emits finished(status=1). No future
     * is created and the fatal watcher is never attached. */
    const struct native_qstring empty={{0,0,0}};
    const struct native_qvariant invalid={{0,0,0,2}};
    native_result(notification,1,&empty,&invalid);
}
#ifndef CAPTURE_ENTRY_HOST_TEST
static int known_image;
static int image(struct dl_phdr_info *i,size_t n,void *opaque) {
    (void)n;(void)opaque;
    if(i->dlpi_name&&i->dlpi_name[0]&&strcmp(i->dlpi_name,"/system/bin/camera-service"))return 0;
    base=i->dlpi_addr;
    static const unsigned char build_id[16]={0xd3,0xe1,0x71,0xed,0x09,0xf9,0x69,0x5b,0xf5,0xe9,0x95,0x11,0xca,0x1f,0xe3,0x7d};
    for(unsigned k=0;k<i->dlpi_phnum;k++)if(i->dlpi_phdr[k].p_type==PT_NOTE){
        const unsigned char *p=(const void*)(base+i->dlpi_phdr[k].p_vaddr);size_t left=i->dlpi_phdr[k].p_memsz;
        while(left>=sizeof(ElfW(Nhdr))){
            ElfW(Nhdr) note;memcpy(&note,p,sizeof note);
            size_t names=((size_t)note.n_namesz+3)&~(size_t)3,desc=((size_t)note.n_descsz+3)&~(size_t)3;
            size_t bytes=sizeof note+names+desc;if(bytes>left)break;
            if(note.n_type==NT_GNU_BUILD_ID&&note.n_namesz==4&&note.n_descsz==16&&!memcmp(p+sizeof note,"GNU",4)&&!memcmp(p+sizeof note+names,build_id,16))known_image=1;
            p+=bytes;left-=bytes;
        }
    }
    return 1;
}
static void jump(unsigned char *p,uintptr_t target){const uint32_t code[2]={0x58000050,0xd61f0200};memcpy(p,code,8);memcpy(p+8,&target,8);}
__attribute__((constructor)) static void install(void){
    if(!owned_source())return;
    dl_iterate_phdr(image,NULL);
    static const unsigned char entry_pin[16]={0xff,0x43,0x02,0xd1,0xfd,0x7b,0x03,0xa9,0xfd,0xc3,0x00,0x91,0xfc,0x6f,0x04,0xa9};
    static const unsigned char result_pin[16]={0xff,0xc3,0x03,0xd1,0xfd,0x7b,0x09,0xa9,0xfd,0x43,0x02,0x91,0xfb,0x53,0x00,0xf9};
    static const unsigned char finished_pin[16]={0xff,0x03,0x01,0xd1,0xfd,0x7b,0x02,0xa9,0xfd,0x83,0x00,0x91,0xf3,0x1b,0x00,0xf9};
    if(!base||!known_image||memcmp((void*)(base+0x260a88),entry_pin,16)||memcmp((void*)(base+0x315ac8),result_pin,16)||memcmp((void*)(base+0x3146e0),finished_pin,16)){
        fprintf(stderr,"X2V_CAPTURE_ENTRY refused image/pin mismatch\n");return;
    }
    unsigned char *entry=(void*)(base+0x260a88);
    unsigned char *tr=mmap(NULL,4096,PROT_READ|PROT_WRITE,MAP_PRIVATE|MAP_ANONYMOUS,-1,0);
    if(tr==MAP_FAILED){fprintf(stderr,"X2V_CAPTURE_ENTRY refused mmap errno=%d\n",errno);return;}
    memcpy(tr,entry,16);jump(tr+16,(uintptr_t)entry+16);__builtin___clear_cache((char*)tr,(char*)tr+32);
    if(mprotect(tr,4096,PROT_READ|PROT_EXEC)){fprintf(stderr,"X2V_CAPTURE_ENTRY refused trampoline errno=%d\n",errno);munmap(tr,4096);return;}
    void *page=(void*)((uintptr_t)entry&~(uintptr_t)4095);
    if(mprotect(page,4096,PROT_READ|PROT_WRITE|PROT_EXEC)){fprintf(stderr,"X2V_CAPTURE_ENTRY refused entry errno=%d\n",errno);munmap(tr,4096);return;}
    original_capture=(capture_fn)tr;native_result=(result_fn)(base+0x315ac8);
    jump(entry,(uintptr_t)capture_entry);__builtin___clear_cache((char*)entry,(char*)entry+16);
    int rx=mprotect(page,4096,PROT_READ|PROT_EXEC)?errno:0;
    fprintf(stderr,"X2V_CAPTURE_ENTRY installed public_start_capture=0x260a88 result_status=1 rx_errno=%d\n",rx);
}
#endif
