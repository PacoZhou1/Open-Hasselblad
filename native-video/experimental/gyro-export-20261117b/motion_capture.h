#ifndef X2V_MOTION_CAPTURE_H
#define X2V_MOTION_CAPTURE_H
#include <stdint.h>
int x2v_motion_begin(int dirfd,unsigned fps);
/* Recording lifecycle is independent of PRAW telemetry file capture. */
void x2v_motion_recording(int active);
struct x2v_motion_stamp { uint64_t mono_ns,boot_ns,raw_ns; };
void x2v_motion_clock(struct x2v_motion_stamp *stamp);
void x2v_motion_frame(uint32_t index,uint32_t sequence,uint64_t source_us,const struct x2v_motion_stamp *stamp);
int x2v_motion_end(unsigned written);
void x2v_motion_release(void);
#endif
