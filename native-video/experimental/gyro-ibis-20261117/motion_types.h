#ifndef X2V_MOTION_TYPES_H
#define X2V_MOTION_TYPES_H
#include <stdint.h>
struct imu_sample { uint64_t ns,seq,boot_ns,raw_ns; float v[6]; uint32_t native_flag;int32_t kernel_mono_delta_us; };
struct video_sample { uint64_t ns,source_us,boot_ns,raw_ns; uint32_t index,sequence,flags,clock_matched; };
_Static_assert(sizeof(struct imu_sample)==64,"IMU disk ABI");
_Static_assert(sizeof(struct video_sample)==48,"video clock disk ABI");
#endif
