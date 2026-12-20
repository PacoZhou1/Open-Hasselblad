#ifndef X2V_LOCAL_MIX
#define X2V_LOCAL_MIX
/* Sparse D30 evaluation of precisely the paired NEON estimator. */
static inline unsigned g50_filtered(const uint16_t *p,int cls,int x,int y,unsigned v){
    const struct x2v_nr n=x2v_frame_nr;
    if(!n.iso || x<8 || x>=3880)return v;
    int other=y^2;
    const uint16_t *q=p+(other-y)*3968;
    int o=other%6==5;
    unsigned l=g50_sample(p-2,cls),r=g50_sample(p+2,cls);
    unsigned u=g50_sample(q-2,o),d=g50_sample(q+2,o),z=g50_sample(q,o);
    unsigned high=v>z?v:z;
    if(high>=n.black+7328)return v;
    unsigned gate=x2v_nr_u(n.base+((high>n.black?high-n.black:0)>>3),n.limit);
    if((z>v?z-v:v-z)>=gate || (l>v?l-v:v-l)>=gate || (r>v?r-v:v-r)>=gate ||
       (u>z?u-z:z-u)>=gate || (d>z?d-z:z-d)>=gate)return v;
    unsigned edges=((l+r)/2+(u+d)/2+1)/2;
    unsigned prediction=((v+z)/2+edges+1)/2;
    return (prediction+(v+prediction)/2+1)/2;
}
#endif
