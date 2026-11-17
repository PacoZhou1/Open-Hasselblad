#define _GNU_SOURCE 1
#include <dlfcn.h>
#include <errno.h>
#include <stdatomic.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include "cache_policy.h"
#include "preview_exposure_pin.h"

/* Only the camera's existing AE caller invokes the real getter. This hook
 * captures its completed result; our telemetry worker never enters libaaa. */
extern void *__loader_dlsym(void *,const char *,const void *);
typedef int (*get_fn)(int,void *);
static _Atomic uintptr_t next_fn;
static _Atomic uint64_t latest_words,latest_at_ns;
static _Atomic unsigned native_calls,valid_samples,logged,provider_verified;
__attribute__((noinline,used)) static void loader_anchor(void) {}
static uint64_t monotonic_ns(void) {
    struct timespec t;
    return clock_gettime(CLOCK_MONOTONIC,&t)==0 ? (uint64_t)t.tv_sec*1000000000ull+(uint64_t)t.tv_nsec : 0;
}
static get_fn resolve(void) {
    uintptr_t v=atomic_load_explicit(&next_fn,memory_order_acquire);
    if (!v) {
        void *p=__loader_dlsym(RTLD_NEXT,"dcam_ae_get_output",(void*)&loader_anchor);
        memcpy(&v,&p,sizeof v);
        if (v) atomic_store_explicit(&next_fn,v,memory_order_release);
    }
    get_fn f;memcpy(&f,&v,sizeof f);return f;
}

static _Atomic uint64_t prr_iso_words,prr_meta_at;
static _Atomic uint32_t prr_shutter_bits,prr_meta_seq;
static atomic_flag prr_meta_writer=ATOMIC_FLAG_INIT;
static void prr_copy_ae(const void *out,uint64_t now) {
    if (atomic_flag_test_and_set_explicit(&prr_meta_writer,memory_order_acquire)) return;
    uint32_t video,still,shutter;
    memcpy(&video,(const char*)out+0x78,4);memcpy(&still,(const char*)out+0x1100,4);
    memcpy(&shutter,(const char*)out+0x68,4);
    atomic_fetch_add_explicit(&prr_meta_seq,1,memory_order_acq_rel);
    atomic_store_explicit(&prr_iso_words,((uint64_t)still<<32)|video,memory_order_relaxed);
    atomic_store_explicit(&prr_shutter_bits,shutter,memory_order_relaxed);
    atomic_store_explicit(&prr_meta_at,now,memory_order_relaxed);
    atomic_fetch_add_explicit(&prr_meta_seq,1,memory_order_release);
    atomic_flag_clear_explicit(&prr_meta_writer,memory_order_release);
}
int x2v_prr_cached_ae(uint32_t out[3]) {
    if (!out) return EINVAL;
    for (unsigned i=0;i<2;i++) {
        uint32_t seq=atomic_load_explicit(&prr_meta_seq,memory_order_acquire);
        if (seq&1) continue;
        uint64_t words=atomic_load_explicit(&prr_iso_words,memory_order_relaxed);
        uint64_t at=atomic_load_explicit(&prr_meta_at,memory_order_relaxed),now=monotonic_ns();
        uint32_t shutter=atomic_load_explicit(&prr_shutter_bits,memory_order_relaxed);
        if (seq!=atomic_load_explicit(&prr_meta_seq,memory_order_acquire)) continue;
        if (!at || !now || now<at || now-at>300000000ull) return EAGAIN;
        out[0]=(uint32_t)words;out[1]=(uint32_t)(words>>32);out[2]=shutter;return 0;
    }
    return EAGAIN;
}

#include "meter_publisher.h"
int dcam_ae_get_output(int channel,void *out) {
    get_fn next=resolve();
    if (!next) return -1003;
    int rc=next(channel,out);
    unsigned calls=atomic_fetch_add(&native_calls,1)+1;
    if (!rc && channel==0 && out) {
        unsigned verified=atomic_load_explicit(&provider_verified,memory_order_acquire);
        if (!verified) {
            void *entry;memcpy(&entry,&next,sizeof entry);
            Dl_info info={0};
            verified=dladdr(entry,&info) && info.dli_fname && strstr(info.dli_fname,"/libaaa.so") &&
                !memcmp(entry,x2v_ae_output_entry,sizeof x2v_ae_output_entry) ? 1u : 2u;
            atomic_store_explicit(&provider_verified,verified,memory_order_release);
        }
        if (verified==1) {
            uint32_t isp,gamma,ev;
            memcpy(&isp,(const unsigned char*)out+0x64,4);
            memcpy(&gamma,(const unsigned char*)out+0x90,4);
            memcpy(&ev,(const unsigned char*)out+0x9c,4);
            uint64_t words=x2v_ae_pack(isp,gamma,ev),now=monotonic_ns();
            if (words && now) {
                atomic_store_explicit(&latest_words,words,memory_order_relaxed);
                atomic_store_explicit(&latest_at_ns,now,memory_order_release);
                atomic_fetch_add(&valid_samples,1);
                meter_copy_native(out,calls,now);
                prr_copy_ae(out,now);
            }
        }
    }
    if (calls==1 || calls==24 || calls==240) {
        if (atomic_fetch_add(&logged,1)<3)
            fprintf(stderr,"X2V_AE_CACHE native_calls=%u valid=%u\n",calls,atomic_load(&valid_samples));
    }
    return rc;
}
int x2v_ae_cached_words(uint32_t out[3]) {
    if (!out) return EINVAL;
    uint64_t at=atomic_load_explicit(&latest_at_ns,memory_order_acquire),now=monotonic_ns();
    if (!at || !now || now<at || now-at>300000000ull) return EAGAIN;
    uint64_t words=atomic_load_explicit(&latest_words,memory_order_relaxed);
    if (!words) return EAGAIN;
    x2v_ae_unpack(words,&out[0],&out[1],&out[2]);
    return 0;
}
