/* Exercise both display paths on the host with real Bayer planes. */
#include "display_dpc.h"
#include "preview_spots.h"
#include <stdlib.h>
unsigned test_pv(uint8_t *buf,size_t size,const uint32_t *sites,size_t n) {
    return preview_spots(buf,size,sites,n);
}
int test_rgb(uint16_t *raw, const uint32_t *sites,size_t n) {
    const size_t samples=X2V_DPC_W*X2V_DPC_H, pixels=samples/16;
    struct prr_dec d={.fva=raw,.width=X2V_DPC_W,.height=X2V_DPC_H,
        .stride=2*X2V_DPC_W,.frame_bytes=2*samples};
    struct prr_dec_meta m={.wb_red=1.9521f,.wb_blue=2.3816f,.gain=1.327148f};
    struct prr_view v;
    uint16_t *ref=malloc(2*samples);
    uint8_t *dest=malloc(pixels*3), *compare=malloc(pixels*3);
    if (!ref || !dest || !compare || n>X2V_DPC_MAX_SITES) abort();
    memcpy(ref,raw,2*samples);
    memcpy(display_map.sites,sites,n*sizeof(uint32_t));
    display_map.count=n;
    prr_view_setup(&v,&m,X2V_DPC_W,X2V_DPC_H,4,0);
    prr_view_rows(&v,raw,d.stride,dest,0,v.out_h);
    unsigned repaired=repair_display(&v,&d,dest,&display_map);
    if (memcmp(raw,ref,2*samples)) abort();
    size_t changed=0;
    if (x2v_dpc_repair(ref,X2V_DPC_W,samples,sites,n,display_map.plan,&changed) ||
        repaired!=changed) abort();
    prr_view_rows(&v,ref,d.stride,compare,0,v.out_h);
    for (size_t i=0;i<pixels*3;i++) if (abs((int)dest[i]-compare[i])>1) abort();
    free(ref); free(dest); free(compare);
    return (int)repaired;
}
