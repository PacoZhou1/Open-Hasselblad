"""Independent cost experiment, never included by motion_match.adapt."""
import motion_match


EARLY = '''
    /* Candidate: when every child already falls on the same flat part of
     * the raw gate, skip the extra 4-lane colour/tone computation for pale
     * pixels. This exception is NOT used by the exact match candidate. */
    if (dst[0]>=249 && dst[1]>=249 && dst[2]>=249 && vminvq_u32(mx)>=4u*65408u) {
        uint32x4_t mn=vminq_u32(vminq_u32(acc[0],acc[1]),vminq_u32(acc[2],acc[3]));
        if (vminvq_u32(mn)>=4u*65408u) return;
        const uint32x4_t u=vmaxq_u32(vminq_u32(acc[0],acc[1]),vminq_u32(acc[2],acc[3]));
        const uint32x4_t z=vminq_u32(vmaxq_u32(acc[0],acc[1]),vmaxq_u32(acc[2],acc[3]));
        if (vminvq_u32(mn)>=4u*31744u && vmaxvq_u32(mn)<=4u*64512u &&
            vminvq_u32(vminq_u32(u,z))>=4u*49152u && vminvq_u32(vmaxq_u32(u,z))>=4u*64512u)
            return;
    }
'''


def adapt(src):
    motion_match.adapt(src)
    path=src/'prr_view.c'
    body=path.read_text()
    key='    float32x4_t q[4],ch[3]={vdupq_n_f32(v->k0[0])'
    assert body.count(key)==1
    path.write_text(body.replace(key,EARLY+key))
    return motion_match.hashlib.sha256(path.read_bytes()).hexdigest()
