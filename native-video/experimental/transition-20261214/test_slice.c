/* Concurrent real row-schedule test. Deliberate spikes on both sides of
 * each seam. Compare every pixel, including padding and dependent rows. */
#include <assert.h>
#include <pthread.h>
#include <stdlib.h>
#include <stdio.h>
#include "slice.h"
#include "row_ticket.h"
#include "dependent_rows.h"
enum { S=3968, N=S*X2V_DPC_H };
static uint16_t ref[N],out[N];
static uint32_t sites[X2V_DPC_MAX_SITES];
static struct x2v_dpc_patch before[X2V_DPC_MAX_SITES],after[X2V_DPC_MAX_SITES];
static struct x2v_slice map;
static struct x2v_row_schedule task;
static unsigned count;

static void *run(void *p) {
    (void)p;unsigned first,last;
    while(x2v_rows_take(&task,X2V_DPC_H,&first,&last)){
        memcpy(out+S*first,ref+S*first,(last-first)*S*sizeof(*ref));
        x2v_slice_interior(&map,out,S,sites,after,first,last);
    }
    return NULL;
}
int main(void) {
    uint64_t changed=0;
    for(int i=0;i<6;i++){
        srand(902+i);
        memset(out,0xda,sizeof out);
        for(size_t j=0;j<N;j++)ref[j]=(unsigned)rand()%(i==0?65536:4096);
        count=0;
        for(int y=2;y<X2V_DPC_H-2;y++) {
            int x=2;
            for (int n=0;n<10;n++) {
                if(n==9)x=X2V_DPC_W-3;
                else if(n>=3)x=200+(n-3)*469+rand()%12;
                else x=2+2*n;
                sites[count++]=y*X2V_DPC_W+x;
                if((rand()&3)==1)ref[S*y+x]=65535;
            }
        }
        assert(x2v_slice_index(&map,sites,count)==0);
        x2v_rows_reset(&task);x2v_slice_reset(&map);
        pthread_t th[3];
        for(unsigned j=0;j<3;++j)assert(!pthread_create(th+j,NULL,run,NULL));
        run(NULL);
        for(unsigned j=0;j<3;++j)assert(!pthread_join(th[j],NULL));
        assert(!memcmp(out,ref,sizeof ref));
        size_t n=0,m=0;
        if(i==5)map.count=0; /* safe fallback */
        assert(!x2v_dpc_repair(ref,S,N,sites,count,before,&n));
        assert(!x2v_slice_finish(&map,out,S,sites,count,after,&m));
        assert(n>0&&n==m&&!memcmp(out,ref,sizeof ref));
        for(unsigned j=0;j<count;++j) {
            assert(before[j].armed==after[j].armed);
            if(before[j].armed)assert(before[j].value==after[j].value);
        }
        assert(x2v_refresh_dependents(ref,S,N,sites,count,before,24+i%2,5)==
               x2v_refresh_dependents(out,S,N,sites,count,after,24+i%2,5));
        assert(!memcmp(out,ref,sizeof ref));
        changed+=n;
    }
    sites[6]=sites[5];
    assert(x2v_slice_index(&map,sites,count)<0&&!map.count);
    printf("6 entire rasters / %d mapped sites each / %llu repairs: bit-exact before and after dependent refresh\n",count,(unsigned long long)changed);
}
