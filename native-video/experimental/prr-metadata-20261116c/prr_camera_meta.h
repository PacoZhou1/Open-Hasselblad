#ifndef X2V_PRR_CAMERA_META_H
#define X2V_PRR_CAMERA_META_H
#include <stdint.h>
#define X2V_WB_POINTS 15
struct prr_wb_point { uint32_t cct; float red,blue; };
struct prr_camera_meta {
    uint32_t valid,iso,video_iso,cct,count;
    int32_t tint;
    float shutter,red,blue;
    struct prr_wb_point wb[X2V_WB_POINTS];
};
int x2v_capture_camera_meta(struct prr_camera_meta *out);
#endif
