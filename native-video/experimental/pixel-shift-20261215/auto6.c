/* Sensor-independent host experiment. The first target is a registration
 * hypothesis (+/-X, -Y); never silently flip a positive vertical sequence. */
#include "auto6.h"
#include "vendor/six_row_kernel.h"
#include <string.h>
typedef uint16_t Quad[4];
typedef uint16_t Triple[3];

size_t x2v_auto6_workspace(unsigned width) {
    if (width<4 || (width&1) || width>32768) return 0;
    return (size_t)(width-1)*(2*sizeof(Quad)+2*sizeof(Triple)+2+4*sizeof(uint16_t));
}

static inline unsigned site(const struct x2v_auto6 *s, unsigned x, unsigned y) {
    return s->plane[(y&1)*2 + (x&1)];
}

static int valid_cfa(const struct x2v_auto6 *s) {
    unsigned mask=0;
    for(unsigned i=0;i<4;i++) {
        if(s->plane[i]>3) return 0;
        mask |= 1u<<s->plane[i];
    }
    return mask==15 && (s->plane[0]&1)==(s->plane[3]&1);
}

static int integer_row(const struct x2v_auto6 *s, unsigned y, Quad *dst) {
    const unsigned x0=s->dx<0;
    const uint16_t *in[4];
    for (unsigned i=0;i<4;i++) {
        in[i]=s->read(s->ctx,i,y-(i&1));
        if(!in[i])return -1;
    }
    for(unsigned x=0;x<s->width-1;x++) {
        unsigned u=x+x0,v=x+1-x0;
        dst[x][site(s,u,y)]   =in[0][u];
        dst[x][site(s,u,y-1)] =in[1][u];
        dst[x][site(s,v,y)]   =in[2][v];
        dst[x][site(s,v,y-1)] =in[3][v];
    }
    return 0;
}

static int half_row(const struct x2v_auto6 *s,unsigned y,Triple *dst,uint8_t *mask) {
    const uint16_t *a=s->read(s->ctx,4,y), *b=s->read(s->ctx,5,y-1);
    if(!a||!b)return -1;
    for(unsigned x=0;x<s->width-1;x++){
        /* The half frames share an x column and differ by one row. Thus
         * exactly one sample is green and the other is either R or B. */
        unsigned u=x+1,p=site(s,u,y),q=site(s,u,y-1);
        unsigned c=(p&1)?q:p;
        dst[x][1]=(p&1)?a[u]:b[u];
        dst[x][c]=(p&1)?b[u]:a[u];
        mask[x]=(uint8_t)(2u|(1u<<c));
    }
    return 0;
}

/* Experimental detail comparator only. Evaluate a half-step cubic along
 * the full RGB lattice. Clamp to observed support to bound ringing. */
static uint16_t cubic(uint16_t a,uint16_t b,uint16_t c,uint16_t d) {
    int sum=19*((int)b+c)-3*((int)a+d);
    int lo=a,hi=a;
    if(b<lo)lo=b;
    if(c<lo)lo=c;
    if(d<lo)lo=d;
    if(b>hi)hi=b;
    if(c>hi)hi=c;
    if(d>hi)hi=d;
    if(sum<=lo*32)return (uint16_t)lo;
    if(sum>=hi*32)return (uint16_t)hi;
    int whole=sum/32,rem=sum%32;
    return (uint16_t)(whole+(rem>16 || (rem==16 && (whole&1))));
}
static void detail_rows(unsigned w, const Quad *older,const Quad *a,const Quad *b,
                        const Quad *later,uint16_t *out) {
    for(unsigned x=1;x+2<w;x++)
        out[x*2+1]=cubic(a[x-1][0],a[x][0],a[x+1][0],a[x+2][0]);
    if(older&&later) for(unsigned x=0;x<w;x++)
        out[w*2+x*2]=cubic(older[x][2],a[x][2],b[x][2],later[x][2]);
}
size_t x2v_auto6_detail_workspace(unsigned width) {
    size_t n=x2v_auto6_workspace(width);
    return n?n+(width-1)*2*sizeof(Quad):0;
}
static int merge(const struct x2v_auto6 *s,int detail) {
    if(!s || !s->read || !s->emit || !valid_cfa(s) ||
       (s->dx!=1 && s->dx!=-1) || s->dy!=-1 ||
       s->height<4 || s->height>32768 || (s->height&1))return -1;
    size_t bytes=detail ? x2v_auto6_detail_workspace(s->width) : x2v_auto6_workspace(s->width);
    if(!bytes)return -1;
    unsigned w=s->width-1;
    void *mem=calloc(1,bytes);
    if(!mem)return -2;
    Quad *a=mem,*b=a+w;
    Quad *older=detail?b+w:NULL,*later=detail?older+w:NULL;
    Triple *cur=(Triple*)(detail?later+w:b+w),*prev=cur+w;
    uint16_t *out=(uint16_t*)(prev+w);
    uint8_t *cv=(uint8_t*)(out+4*w),*pv=cv+w;
    int rc=-3;
    if(integer_row(s,1,a) || (detail && integer_row(s,2,b)))goto done;
    for(unsigned y=1;y<s->height;y++) {
        if(detail) {
            if(y+2<s->height && integer_row(s,y+2,later))goto done;
        } else if(y+1<s->height && integer_row(s,y+1,b))goto done;
        if(half_row(s,y,cur,cv))goto done;
        SixNativeRow ctx={w,a,y+1<s->height?b:a,cur,y==1?cur:prev,
                            cv,y==1?cv:pv,out};
        six_native_range(0,w,&ctx);
        if(detail)detail_rows(w,y>1?older:NULL,a,b,y+2<s->height?later:NULL,out);
        if(s->emit(s->ctx,(y-1)*2,out,4*w)){rc=-4;goto done;}
        if(detail){
            Quad *spare=older;older=a;a=b;b=later;later=spare;
        } else {
            Quad *temp=a;a=b;b=temp;
        }
        Triple *t=cur;cur=prev;prev=t;
        uint8_t *u=cv;cv=pv;pv=u;
    }
    rc=0;
done:
    free(mem);
    return rc;
}

int x2v_auto6_merge(const struct x2v_auto6 *s){return merge(s,0);}
int x2v_auto6_detail(const struct x2v_auto6 *s){return merge(s,1);}
