/* One read per six-shot stripe. Keep two previous rows for the shifted CFA
 * stencil. An unverified output remains a private, unpublished temp file.
 * The full-frame stable_light() remains the independent --check oracle. */
#include "auto6.h"
enum { CHUNK=64, RING=3, KEEP=2, MAXW=11904, TRIM=11656, EMIT=12 };
typedef struct {
    cell band[6][RING][GRIDW];
    unsigned char window[5][7][GRIDW];
    unsigned vertical[5][GRIDW];
    double sum[5][4][2];
    int covered;
} stability;
typedef struct {
    stability light;
    const layout *p;
    unsigned first,limit,next,queued;
    int rejected;
    uint16_t lines[6][CHUNK+KEEP][MAXW];
    uint16_t pairs[EMIT][4*(TRIM-1)];
} stripe;

static void integrate_band(stability *s, const stripe *w, int index, unsigned start, int lines){
    for(int f=0;f<6;f++){
        cell *dest=s->band[f][index%RING];
        memset(dest,0,GRIDW*sizeof(cell));
        for(int i=0;i<lines;i++){
            const uint16_t *a=w->lines[f][start+i];
            int channel=(i&1)*2;
            for(int x=0;x<TRIM;x+=2){
                dest[x>>4].sum[channel]+=a[x];
                dest[x>>4].sum[channel+1]+=a[x+1];
            }
        }
    }
}
static int outside(const stability *s,int y,int x,int n,double v){
    // Only queried away from the incomplete final row and column.
    double lo=65535.,hi=-65535.;
    for(int i=y-1;i<=y+1;i++)for(int j=x-1;j<=x+1;j++){
        double z=(double)s->band[0][i%RING][j].sum[n]/64.-4096.;
        if(z<lo)lo=z;
        if(z>hi)hi=z;
    }
    return v>hi+1536.+.2*fmax(0.,hi) || v<lo-1536.-.2*fmax(0.,lo);
}
static int vote_band(stability *s,int y){
    if(s->covered!=y)return -1;
    for(int f=0;f<5;f++){
        unsigned char *motion=s->window[f][y%7];
        const unsigned char *above=s->window[f][(y+6)%7];
        unsigned *row=s->vertical[f];
        unsigned total=0;
        for(int x=0;x<GRIDW;x++){
            int area=(x==GRIDW-1?8:16)*(y==GRIDH-1?6:16)/4;
            int bad=0;
            unsigned severe=0;
            for(int n=0;n<4;n++){
                double u=(double)s->band[0][y%RING][x].sum[n]/area-4096.;
                double v=(double)s->band[f+1][y%RING][x].sum[n]/area-4096.;
                if(u>480 && u<53500){s->sum[f][n][0]+=u;s->sum[f][n][1]+=v;}
                if(fabs(u-v)>200+.15*fmax(0,u)){
                    bad++;
                    if(x>=1&&y>=1&&x<GRIDW-2&&y<GRIDH-2&&fabs(u-v)>1536.&&outside(s,y,x,n,v))
                        severe|=2u<<n;
                }
            }
            row[x]-=motion[x]&1u;
            motion[x]=(unsigned char)((bad>=2)|severe);
            row[x]+=motion[x]&1u;
            if(y>=2 && x>=2 && (motion[x]&motion[x-1]&above[x]&above[x-1]&30u))
                return -1;
            total+=row[x];
            if(x>=7)total-=row[x-7];
            if(total>=23)return -1;
        }
    }
    s->covered++;
    return 0;
}
static int finish_stability(stability *s){
    if(s->covered!=GRIDH)return -1;
    for(int f=0;f<5;f++)for(int n=0;n<4;n++){
        double u=s->sum[f][n][0],v=s->sum[f][n][1];
        if(u<1.e6 || fabs(v-u)>u*.025)return -1;
    }
    return 0;
}
static int fill_chunk(stripe *s){
    unsigned y=s->limit;
    const layout *p=s->p;
    if(y>=p->h)return -1;
    unsigned lines=p->h-y;
    if(lines>CHUNK)lines=CHUNK;
    for(int f=0;f<6;f++){
        if(y)memcpy(s->lines[f],s->lines[f][CHUNK],sizeof(s->lines[f][0])*KEEP);
        if(sample_raw(p,f,(int)y,0,s->lines[f][KEEP],2*((lines-1)*MAXW+TRIM)))return -1;
    }
    s->first=y;
    s->limit+=lines;
    for(unsigned j=0;j<lines;j+=16){
        int k=(int)((y+j)>>4);
        integrate_band(&s->light,s,k,j+KEEP,lines-j<16?(int)(lines-j):16);
        if((k>0 && vote_band(&s->light,k-1)) ||
           (k==GRIDH-1 && (vote_band(&s->light,k)||finish_stability(&s->light)))){
            s->rejected=1;
            return -1;
        }
    }
    return 0;
}
static const uint16_t *stripe_get(void *ctx,unsigned i,unsigned y){
    stripe *s=ctx;
    if(i>=6||y>=s->p->h||y+KEEP<s->first)return NULL;
    if(y>=s->limit && fill_chunk(s))return NULL;
    if(y>=s->limit||y+KEEP<s->first)return NULL;
    return s->lines[i][y+KEEP-s->first];
}
static int stripe_push(void *ctx,unsigned y,const uint16_t *in,size_t n){
    stripe *s=ctx;
    if(y!=s->next||n!=4*(TRIM-1)||y>=2*(s->p->h-1))return -1;
    memcpy(s->pairs[s->queued++],in,n*sizeof(*in));
    s->next+=2;
    if(s->queued==EMIT||s->next==2*(s->p->h-1)){
        size_t left=s->queued*sizeof(s->pairs[0]);
        const unsigned char *data=(const unsigned char *)s->pairs;
        while(left){
            ssize_t got=write(s->p->fd[6],data,left);
            if(got<0&&errno==EINTR)continue;
            if(got<=0)return -1;
            data+=got;
            left-=(size_t)got;
        }
        s->queued=0;
    }
    return 0;
}
static int merge_stripes(const layout *p){
    struct stat st;
    if(p->w!=TRIM||p->h!=8742||p->stride!=MAXW||
       fstat(p->fd[6],&st)||!S_ISREG(st.st_mode)||
       st.st_size!=(off_t)p->offset[6]||lseek(p->fd[6],0,SEEK_END)!=st.st_size)return -1;
    stripe *slot=calloc(1,sizeof(*slot));
    if(!slot)return -1;
    slot->p=p;
    struct x2v_auto6 run={p->w,p->h,{0},p->dx,-1,slot,stripe_get,stripe_push};
    memcpy(run.plane,p->phase,4);
    int rc=x2v_auto6_merge(&run);
    if(slot->rejected)rc=-31;
    if(!rc && (slot->next!=2*(p->h-1)||slot->queued||slot->limit!=p->h||
          slot->light.covered!=GRIDH||fstat(p->fd[6],&st)||
          st.st_size!=(off_t)(p->offset[6]+8ull*(p->w-1)*(p->h-1))))rc=-1;
    free(slot);
    return rc;
}
_Static_assert(sizeof(stripe)<12u*1024*1024,"Auto6 core exceeds 12 MiB");
