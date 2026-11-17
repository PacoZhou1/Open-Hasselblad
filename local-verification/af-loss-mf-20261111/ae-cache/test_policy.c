#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include "cache_policy.h"
int main(void) {
    uint32_t a,b,c;
    uint64_t p=x2v_ae_pack(1048576u,65536u,1280u);
    assert(p); x2v_ae_unpack(p,&a,&b,&c);
    assert(a==1048576u && b==65536u && c==1280u);
    p=x2v_ae_pack(4096u,256u,0u); x2v_ae_unpack(p,&a,&b,&c);
    assert(a==4096u && b==256u && c==0u);
    assert(!x2v_ae_pack(0,256,0));
    assert(!x2v_ae_pack(1048577,256,0));
    assert(!x2v_ae_pack(4096,0,0));
    assert(!x2v_ae_pack(4096,65537,0));
    assert(!x2v_ae_pack(4096,256,1281));
    puts("PASS coherent native AE value and input bounds");
}
