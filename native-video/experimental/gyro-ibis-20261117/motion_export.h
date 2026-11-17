#ifndef X2V_MOTION_EXPORT_H
#define X2V_MOTION_EXPORT_H
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include "motion_types.h"
struct motion_export_info {
    uint64_t epoch_ns, exported, interpolated;
    int clock_verified, source_cadence_verified, start_covered, end_covered;
    int64_t receiver_offset_ns;
    uint64_t receiver_jitter_ns;
};
int x2v_motion_export(FILE *g,int imu_fd,const struct video_sample *frames,size_t nf,
                      unsigned fps,unsigned written,struct motion_export_info *info);
const char *x2v_motion_time_map(const struct motion_export_info *info);
#endif
