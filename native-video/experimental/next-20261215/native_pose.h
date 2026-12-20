/* Offline optical gate for one six-shot group. The actuator request
 * never supplies a measured position. All displacements are image pixels. */
#ifndef X2V_NATIVE_POSE
#define X2V_NATIVE_POSE
#include "rows_file.h"
#include <math.h>
#include <string.h>
#include <stdlib.h>
#include <errno.h>
#include <unistd.h>
#include <stdio.h>
enum { BOX=256, MARGIN=16, PHASES=4, SIDE=2*BOX };
typedef float plane[BOX][BOX];
struct field {plane c[PHASES];};
struct vec { double x,y; };
struct obs { struct vec d; int ok; };
static int sample_raw(const layout *p,int frame,int y,int x,void *dst,size_t count){
    off_t at=p->offset[frame]+2ull*(p->stride*(unsigned)y+(unsigned)x);
    while(count){
        ssize_t k=pread(p->fd[frame],dst,count,at);
        if(k<0 && errno==EINTR)continue;
        if(k<=0)return -1;
        count-=(size_t)k;
        dst=(char*)dst+k;at+=k;
    }
    return 0;
}
static void soften(plane input,plane temp) {
    // Two five-sample box passes, using only fully supported interiors.
    for(int r=0;r<2;r++){
        int end=BOX-2-2*r;
        for(int y=2*r;y<BOX-2*r;y++)for(int x=2+2*r;x<end;x++){
            const float *p=&input[y][x];
            temp[y][x]=.2f*(p[-2]+p[-1]+p[0]+p[1]+p[2]);
        }
        for(int y=2+2*r;y<end;y++)for(int x=2+2*r;x<end;x++)
            input[y][x]=.2f*(temp[y-2][x]+temp[y-1][x]+temp[y][x]+temp[y+1][x]+temp[y+2][x]);
    }
}
static int patch(const layout *p,int f,int x,int y,struct field *out,plane temp) {
    uint16_t line[SIDE];
    if((x|y)&1 || x<0 || y<0 || x+SIDE>(int)p->w || y+SIDE>(int)p->h)return -1;
    for(int i=0;i<SIDE;i++){
        if(sample_raw(p,f,y+i,x,line,sizeof(line)))return -1;
        for(int j=0;j<SIDE;j++)out->c[(i&1)*2+(j&1)][i/2][j/2]=line[j];
    }
    for(int k=0;k<4;k++)soften(out->c[k],temp);
    return 0;
}
static struct obs estimate(plane a,plane b){
    double xx=0,yy=0,xy=0,xt=0,yt=0,tt=0;
    unsigned n=0;
    for(int y=MARGIN;y<BOX-MARGIN;y+=2)for(int x=MARGIN;x<BOX-MARGIN;x+=2){
        double gx=(8.*(a[y][x+1]-a[y][x-1]+b[y][x+1]-b[y][x-1])
                   +a[y][x-2]-a[y][x+2]+b[y][x-2]-b[y][x+2])/24.;
        double gy=(8.*(a[y+1][x]-a[y-1][x]+b[y+1][x]-b[y-1][x])
                   +a[y-2][x]-a[y+2][x]+b[y-2][x]-b[y+2][x])/24.;
        double delta=a[y][x]-b[y][x];
        xx+=gx*gx;xy+=gx*gy;yy+=gy*gy;xt+=gx*delta;yt+=gy*delta;tt+=delta*delta;n++;
    }
    double det=xx*yy-xy*xy;
    if(xx+yy<3*n || det<.018*(xx+yy)*(xx+yy))return (struct obs){0};
    double dx=(xt*yy-yt*xy)/det,dy=(yt*xx-xt*xy)/det;
    if(!isfinite(dx+dy)||fabs(dx)>1.4||fabs(dy)>1.4||tt-xt*dx-yt*dy>.16*(xx+yy))
        return (struct obs){0};
    return (struct obs){{2*dx,2*dy},1};
}
static double length_between(struct vec a,struct vec b) {
    return hypot(a.x-b.x,a.y-b.y);
}
static int optical_check(layout *p){
    struct field *ref=calloc(1,sizeof(*ref)),*trial=calloc(1,sizeof(*trial));
    plane *scratch=calloc(1,sizeof(*scratch));
    int ok=-1,tiles=0,cols=0,rows=0;
    struct vec all[6][9]={0};
    if(!ref||!trial||!scratch)goto done;
    for(int pos=0;pos<9;pos++){
        int i=pos%3,j=pos/3;
        int x=2*(int)((p->w*(.16+i*.34)-BOX)*.5+.5);
        int y=2*(int)((p->h*(.16+j*.34)-BOX)*.5+.5);
        if(patch(p,0,x,y,ref,*scratch))goto done;
        int textured=0;
        for(int k=0;k<4;k++)textured+=estimate(ref->c[k],ref->c[k]).ok;
        if(textured<2)continue;
        for(int f=1;f<6;f++){
            if(patch(p,f,x,y,trial,*scratch))goto done;
            struct obs fit[4];int votes=0;
            struct vec d={0};
            for(int k=0;k<4;k++){
                fit[k]=estimate(ref->c[k],trial->c[k]);
                if(!fit[k].ok)continue;
                d.x+=fit[k].d.x;d.y+=fit[k].d.y;votes++;
            }
            if(votes<2)goto done;
            d.x/=votes;d.y/=votes;
            for(int k=0;k<4;k++)if(fit[k].ok&&length_between(d,fit[k].d)>.12)goto done;
            all[f][tiles]=d;
        }
        tiles++;rows|=1<<j;cols|=1<<i;
    }
    if(tiles<5 || cols!=7 || rows!=7)goto done;
    int dx=all[2][0].x<0 ? -1 : 1;
    struct vec expected[6]={{0,0},{0,-1},{dx,0},{dx,-1},{.5*dx,-.5},{.5*dx,-1.5}};
    for(int f=1;f<6;f++){
        struct vec d={0};
        for(int k=0;k<tiles;k++){d.x+=all[f][k].x;d.y+=all[f][k].y;}
        d.x/=tiles;d.y/=tiles;
        printf("pose %d %.5f %.5f tiles=%d\n",f,d.x,d.y,tiles);
        if(length_between(d,expected[f])>.20)goto done;
        for(int k=0;k<tiles;k++)if(length_between(d,all[f][k])>.15)goto done;
    }
    p->dx=dx;ok=0;
done:
    free(scratch);free(trial);free(ref);
    return ok;
}
// A second pass covers regions between the registration patches. Use all
// four phases. It is deliberately conservative for low information scenes.
enum { GRIDW=(11656+15)/16, GRIDH=(8742+15)/16 };
typedef struct {uint32_t sum[4];} cell;
/* The broad brightness vote below can miss a small moving detail or
 * an object differing on only one CFA colour. Account for a <=1.5 px
 * translation by including adjacent reference cells. Restrict this
 * finer veto to large, coherent residuals, not individual hot pixels. */
static int escaped(const cell *a,int k,int channel,double v) {
    double lo=65535.,hi=-65535.;
    for(int i=-1;i<=1;i++)for(int j=-1;j<=1;j++){
        double z=(double)a[k+i*GRIDW+j].sum[channel]/64.-4096.;
        if(z<lo)lo=z;
        if(z>hi)hi=z;
    }
    return v>hi+1536.+.2*fmax(0.,hi) || v<lo-1536.-.2*fmax(0.,lo);
}
static int integrate(const layout *p,unsigned f,cell *out){
    uint16_t line[11656];
    memset(out,0,sizeof(*out)*GRIDW*GRIDH);
    for(unsigned y=0;y<p->h;y++){
        if(sample_raw(p,f,(int)y,0,line,p->w*2))return -1;
        cell *dest=&out[(y>>4)*GRIDW];
        for(unsigned x=0;x<p->w;x+=2){
            dest[x>>4].sum[(y&1)*2]+=line[x];
            dest[x>>4].sum[(y&1)*2+1]+=line[x+1];
        }
    }
    return 0;
}
static int stable_light(const layout *p){
    int rc=-1;
    if(p->w!=11656||p->h!=8742)return rc;
    cell *a=malloc(GRIDW*GRIDH*sizeof(cell)),*b=malloc(GRIDW*GRIDH*sizeof(cell));
    unsigned char *motion=malloc(GRIDW*GRIDH);
    if(!a || !b || !motion || integrate(p,0,a))goto done;
    for(unsigned f=1;f<6;f++){
        if(integrate(p,f,b))goto done;
        double ref[4]={0},now[4]={0};
        for(int y=0;y<GRIDH;y++)for(int x=0;x<GRIDW;x++){
            unsigned k=y*GRIDW+x;
            int bad=0;
            unsigned severe=0;
            int area=(x==GRIDW-1?8:16)*(y==GRIDH-1?6:16)/4;
            for(int n=0;n<4;n++){
                double u=(double)a[k].sum[n]/area-4096.;
                double v=(double)b[k].sum[n]/area-4096.;
                if(u>480 && u<53500){ref[n]+=u;now[n]+=v;}
                if(fabs(u-v)>200+.15*fmax(0,u)){
                    bad++;
                    if(x>=1&&y>=1&&x<GRIDW-2&&y<GRIDH-2&&
                       fabs(u-v)>1536.&&escaped(a,(int)k,n,v))severe|=2u<<n;
                }
            }
            motion[k]=(bad>=2)|severe;
        }
        for(int n=0;n<4;n++)if(ref[n]<1.e6 || fabs(now[n]-ref[n])>ref[n]*.025)goto done;
        unsigned row[GRIDW]={0};
        for(int y=0;y<GRIDH;y++){
            unsigned total=0;
            for(int x=0;x<GRIDW;x++){
                int k=y*GRIDW+x;
                row[x]+=motion[k]&1u;
                if(y>=7)row[x]-=motion[k-7*GRIDW]&1u;
                if(y>=2&&x>=2){
                    unsigned mask=motion[k]&motion[k-1]&motion[k-GRIDW]&motion[k-GRIDW-1];
                    if(mask&30u)goto done;
                }
                total+=row[x];
                if(x>=7)total-=row[x-7];
                if(total>=23)goto done;
            }
        }
    }
    rc=0;
done:
    free(a);free(b);free(motion);
    return rc;
}
#endif
