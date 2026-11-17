#define _GNU_SOURCE 1
#include "prr_camera_meta.h"
#include "native_wb_pin.h"
#include <dlfcn.h>
#include <string.h>
#include <math.h>
#include <stdint.h>

extern void *__loader_dlsym(void *,const char *,const void *);
/* Completed AE values, copied by the existing native caller, never a second AE call. */
extern int x2v_prr_cached_ae(uint32_t out[3]) __attribute__((weak));
typedef void *(*context_fn)(int);
__attribute__((noinline,used)) static void anchor(void) {}
static uint32_t u32(const void *p,size_t off) { uint32_t x;memcpy(&x,(const char*)p+off,4);return x; }
static void *ptr(const void *p,size_t off) { void *x;memcpy(&x,(const char*)p+off,sizeof x);return x; }

int x2v_capture_camera_meta(struct prr_camera_meta *out) {
    memset(out,0,sizeof *out);
    uint32_t ae[3];
    if (!x2v_prr_cached_ae || x2v_prr_cached_ae(ae)) return -1;
    if (ae[0]<25 || ae[0]>51200 || ae[1]<25 || ae[1]>51200) return -2;
    float shutter;memcpy(&shutter,&ae[2],4);
    if (!isfinite(shutter) || shutter<=0.0f || shutter>1.0f) return -3;
    void *entry=__loader_dlsym(RTLD_DEFAULT,"get_scene_awb_context",(void*)&anchor);
    Dl_info info={0};
    if (!entry || !dladdr(entry,&info) || !info.dli_fname || !strstr(info.dli_fname,"/libaaa.so") ||
        memcmp(entry,x2v_get_awb_context_pin,sizeof x2v_get_awb_context_pin)) return -4;
    context_fn get;memcpy(&get,&entry,sizeof get);
    /* This pinned 16-byte native accessor just loads the channel context pointer.
     * No algorithm run, command, mutex, allocation, file I/O, or memory write. */
    const unsigned char *ctx=get(0);
    if (!ctx || u32(ctx,0x170)!=1) return -5;
    const unsigned char *cal=ctx+0x14fc;
    uint32_t count=u32(cal,0);
    if (count<2 || count>X2V_WB_POINTS) return -6;
    for (uint32_t i=0;i<count;i++) {
        const unsigned char *p=cal+4+16*i;
        uint32_t ct=u32(p,0),red=u32(p,4),blue=u32(p,8);
        if (ct<1500 || ct>15000 || (i && ct<=out->wb[i-1].cct) || red<512 || red>60000 || blue<512 || blue>60000) return -7;
        out->wb[i]=(struct prr_wb_point){ct,red/4096.0f,blue/4096.0f};
    }
    const void *cfg=ptr(ctx,0xb2028);
    if (!cfg) return -8;
    size_t cct_offset=u32(cfg,0x40)==0 ? 0xb21b8 : 0xb21c4;
    uint32_t cct=u32(ctx,cct_offset),r=u32(ctx,0xb2170),g=u32(ctx,0xb2174),b=u32(ctx,0xb2178);
    int32_t tint;memcpy(&tint,ctx+cct_offset+4,4);
    /* Reject a concurrently replaced result instead of blending two WB states. */
    if (cct!=u32(ctx,cct_offset) || r!=u32(ctx,0xb2170) || g!=u32(ctx,0xb2174) || b!=u32(ctx,0xb2178)) return -9;
    if (cct<out->wb[0].cct || cct>out->wb[count-1].cct || r<512 || r>60000 || g<512 || g>60000 || b<512 || b>60000) return -10;
    out->iso=ae[1];out->video_iso=ae[0];out->shutter=shutter;out->cct=cct;out->tint=tint;
    out->red=(float)r/g;out->blue=(float)b/g;out->count=count;
    /* Keep the native as-shot tint while changing CCT. The curve shape is the
     * camera's calibrated manual LUT, anchored to this clip's native RGB gains.
     * No scene statistics are fitted and no independent colour matrix is invented. */
    uint32_t i=0;while (i+2<count && cct>out->wb[i+1].cct) i++;
    float t=(float)(cct-out->wb[i].cct)/(out->wb[i+1].cct-out->wb[i].cct);
    float ref_r=out->wb[i].red+t*(out->wb[i+1].red-out->wb[i].red);
    float ref_b=out->wb[i].blue+t*(out->wb[i+1].blue-out->wb[i].blue);
    float scale_r=out->red/ref_r,scale_b=out->blue/ref_b;
    for (i=0;i<count;i++) {out->wb[i].red*=scale_r;out->wb[i].blue*=scale_b;}
    out->valid=1;return 0;
}
