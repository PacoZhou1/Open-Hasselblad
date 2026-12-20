/* Same integer rounding as x2v_cross, for D30 sparse red/blue repair.
 * y is the coordinate within the 3888x2912 raster, never a sensor offset. */
#ifndef X2V_LOCAL_MIX
#define X2V_LOCAL_MIX
static inline unsigned g50_filtered(const uint16_t *p,int cls,int x,int y,unsigned v) {
    const struct x2v_nr n=x2v_frame_nr;
    if(!n.iso||x<8||x>=3880||y<2||y>=2910)return v;
    unsigned s=v>n.black?v-n.black:0;
    if(s>=7328)return v;
    unsigned gate=x2v_nr_u(n.base+(s>>3),n.limit);
    unsigned a=g50_sample(p-2,cls),b=g50_sample(p+2,cls);
    unsigned t=g50_sample(p-7936,y%6==1),d=g50_sample(p+7936,y%6==3);
    if((a>v?a-v:v-a)>=gate||(b>v?b-v:v-b)>=gate||
       (t>v?t-v:v-t)>=gate||(d>v?d-v:v-d)>=gate)return v;
    unsigned m=((a+b)/2+(t+d)/2+1)/2;
    return (m+(m+v)/2+1)/2;
}
#endif
