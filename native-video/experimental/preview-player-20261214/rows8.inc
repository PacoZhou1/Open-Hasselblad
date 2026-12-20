/* Playback only, not the sensor path. Four 8x8 blocks give four pixels;
 * integrate all photosites so that a fast pan doesn't alias at the tap. */
static int rows8_neon(const struct prr_view *v,const uint16_t *base,int sp,uint8_t *o)
{
    int x=0;
    for(;x+4<=v->out_w;x+=4,o+=12) {
        uint32x4_t part[4][2]={0};
        for(int y=0;y<8;y++) {
            const uint16_t *in=base+(size_t)y*sp+8*x;
            if(x+24<=v->out_w)__builtin_prefetch(in+144);
            for(int half=0;half<2;half++) {
                uint16x8x2_t pair=vld2q_u16(in+16*half);
                const int offset=(y&1)*2;
                part[offset][half]=vpadalq_u16(part[offset][half],pair.val[0]);
                part[offset+1][half]=vpadalq_u16(part[offset+1][half],pair.val[1]);
            }
        }
        float32x4_t ch[3]={vdupq_n_f32(v->k0[0]),vdupq_n_f32(v->k0[1]),vdupq_n_f32(v->k0[2])};
        float32x4_t q4[4];
        for(int j=0;j<4;j++){
            float32x4_t q=vcvtq_f32_u32(vpaddq_u32(part[j][0],part[j][1]));
            for(int c=0;c<3;c++)ch[c]=vfmaq_n_f32(ch[c],q,v->k[c][j]);
            /* Thresholds in the highlight shoulder count four, not sixteen. */
            q4[j]=vmulq_n_f32(q,0.25f);
        }
        dr_shoulder_neon(ch,q4);
        int32_t idx[3][4];
        for(int channel=0;channel<3;channel++) {
            int32x4_t i=vcvtq_s32_f32(ch[channel]);
            vst1q_s32(idx[channel],vminq_s32(vmaxq_s32(i,vdupq_n_s32(0)),vdupq_n_s32(4095)));
        }
        for(int i=0;i<4;i++)
            for(int c=0;c<3;c++)o[3*i+c]=v->lut[idx[c][i]];
    }
    return x;
}
