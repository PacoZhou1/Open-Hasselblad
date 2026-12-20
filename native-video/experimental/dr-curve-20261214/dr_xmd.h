/* Optional: consume an already copied, pinned, source-frame XMD snapshot.
 * This file never queries a device or dereferences a vendor frame descriptor. */
#ifndef X2V_DR_XMD_H
#define X2V_DR_XMD_H
#include "dr_batch.h"
#include "metadata_sample.h"
static inline int dr_meta_from_xmd(const struct xmd_snapshot *s, struct dr_meta *m)
{
    if (!s || !m || s->state!=XMD_OK || s->observed_writer_count ||
        (s->container_permission!=1 && s->container_permission!=3)) return -1;
    struct dr_meta out={.stamp_us=s->native_timestamp,.frame_id=s->frame_id};
    const uint32_t tags[4]={0x3ea,0x3ee,0x41d,0x41f};
    const int types[4]={6,4,5,5};
    void *fields[4]={&out.shutter_seconds,&out.video_iso,&out.analog_raw,&out.digital_raw};
    unsigned seen=0;
    for (unsigned i=0;i<XMD_FIELD_COUNT;++i) {
        const struct xmd_field *f=&s->fields[i];
        for (unsigned j=0; j<4; ++j) {
            if (f->tag!=tags[j]) continue;
            if (f->state!=XMD_COPIED || f->native_type!=types[j] || f->native_count!=1 ||
                f->copied_bytes!=4 || (seen&(1u<<j))) return -1;
            memcpy(fields[j],f->data,4);
            seen|=1u<<j;
        }
    }
    if (seen!=15) return -1;
    *m=out;
    return 0;
}
#endif
