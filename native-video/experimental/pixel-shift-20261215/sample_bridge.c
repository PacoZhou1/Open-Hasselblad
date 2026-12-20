/* Host-only memory adapter for small numerical tests, never the camera
 * path. Contiguous source[6][h][w], output[h*2-2][w*2-2]. */
#include "auto6.h"
#include <string.h>
struct memory_pair {
    const uint16_t *input;
    uint16_t *result;
    unsigned w,h;
};
static const uint16_t *sample_row(void *user,unsigned frame,unsigned y) {
    const struct memory_pair *m=user;
    if(frame>=6 || y>=m->h)return NULL;
    return m->input+((size_t)frame*m->h+y)*m->w;
}
static int write_rows(void *user,unsigned start,const uint16_t *data,size_t count) {
    const struct memory_pair *m=user;
    if(start%2 || start>=2*(m->h-1) || count!=4*(m->w-1))return -1;
    memcpy(m->result+(size_t)start*(m->w-1)*2,data,count*sizeof(uint16_t));
    return 0;
}
int merge_test(const uint16_t *input,uint16_t *result,unsigned w,unsigned h,int dx,int mode){
    if(!input || !result || w>2048 || h>2048)return -1;
    struct memory_pair a={input,result,w,h};
    struct x2v_auto6 conf={w,h,{0,1,3,2},dx,-1,&a,sample_row,write_rows};
    return mode?x2v_auto6_detail(&conf):x2v_auto6_merge(&conf);
}
