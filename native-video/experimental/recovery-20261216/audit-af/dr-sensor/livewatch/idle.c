/* Host adapter for archived, unmodified pv_raw_take. */
#include "pv_raw.h"

int idle_sum(const uint16_t *src,size_t count,struct pvr_frame *out,size_t bytes) {
    if(!src||!out||count<(size_t)2946*3968||bytes<sizeof *out)return -1;
    pv_raw_take(out,src);
    return 0;
}
