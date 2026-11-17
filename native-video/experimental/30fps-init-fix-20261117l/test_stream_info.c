#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "fps_guard_session.c"
int x2v_mode21_vendor_allowed(void){return 1;}
static unsigned calls,checks;
static void *seen_ctx,*seen_out;
static int seen_query,seen_property;
static int native_mock(void *ctx,int query,int property,void *out){
    calls++;seen_ctx=ctx;seen_query=query;seen_property=property;seen_out=out;
    if(out)memset(out,0x73,12);
    return -777;
}
static unsigned char context[0x248],modes[28][132],sensor[0x750];
static X2vFpsGuard owner;
static void setptr(void *p,uintptr_t v){memcpy(p,&v,8);}
static void reset(void){
    memset(context,0,sizeof context);memset(sensor,0,sizeof sensor);
    memset(&owner,0,sizeof owner);memset(guards,0,sizeof guards);
    owner.installed=owner.ready=1;owner.context=context;owner.modes=(void*)modes;
    owner.bias=(uintptr_t)sensor-0x5ab4b0;guards[0]=&owner;
    setptr(context+0x1e0,(uintptr_t)modes);uint32_t count=28;
    memcpy(context+0x1e8,&count,4);context[0x39]=0xff;
    setptr(context+0x110,(uintptr_t)sensor);
    setptr(sensor+0xe8,owner.bias+0x8ab48);native_stream_info=native_mock;calls=0;
}
static void rejected(int query,int property,uintptr_t pc){
    unsigned char out[28],before[28];memset(out,0xa5,sizeof out);memcpy(before,out,sizeof out);
    assert(owned_stream_info_at(context,query,property,out+8,pc)==-3);
    assert(!memcmp(out,before,sizeof out)&&calls==0);checks++;
}
int main(void){
    for(unsigned bits=0;bits<256;bits++){
        reset();sensor[0x678+0x5c]=(unsigned char)bits;
        unsigned char out[28],old_context[sizeof context],old_sensor[sizeof sensor];
        memset(out,0xa5,sizeof out);memcpy(old_context,context,sizeof context);memcpy(old_sensor,sensor,sizeof sensor);
        unsigned bpp=(bits+7)/8,stride=(7312*bpp)&65535;
        unsigned char expected[12]={(unsigned char)bits,(unsigned char)bpp,
            (unsigned char)stride,(unsigned char)(stride>>8),48,0,0,0,0x90,0x1c,0xe7,1};
        errno=E2BIG;
        assert(owned_stream_info_at(context,0xff,5,out+8,owner.bias+0x2ce300)==0);
        assert(errno==E2BIG);
        assert(!memcmp(out+8,expected,12)&&!memcmp(context,old_context,sizeof context)&&!memcmp(sensor,old_sensor,sizeof sensor));
        for(unsigned i=0;i<8;i++)assert(out[i]==0xa5&&out[20+i]==0xa5);
        assert(calls==0);checks++;
    }
    assert(stream_info_witnesses==4);stream_info_witnesses=0;
    for(unsigned current=0;current<28;current++){
        reset();context[0x39]=(unsigned char)current;unsigned char out[12]={0};
        assert(owned_stream_info_at(context,0x1234,0x5678,out,0)==-777);
        assert(calls==1&&seen_ctx==context&&seen_out==out&&seen_query==0x1234&&seen_property==0x5678);
        for(unsigned i=0;i<12;i++)assert(out[i]==0x73);checks++;
    }
    assert(stream_info_witnesses==0);
    reset();rejected(0xff,5,owner.bias+0x2cf1ac); /* per-frame pre_filter */
    reset();rejected(0xff,5,owner.bias+0x2ce304);
    reset();rejected(0xff,4,owner.bias+0x2ce300);
    reset();rejected(0,5,owner.bias+0x2ce300);
    reset();context[0x39]=28;rejected(0xff,5,owner.bias+0x2ce300);
    reset();context[0x39]=254;rejected(0xff,5,owner.bias+0x2ce300);
    reset();owner.ready=0;rejected(0xff,5,owner.bias+0x2ce300);
    reset();setptr(context+0x1e0,(uintptr_t)modes+132);rejected(0xff,5,owner.bias+0x2ce300);
    reset();uint32_t wrong_count=256;memcpy(context+0x1e8,&wrong_count,4);rejected(0xff,5,owner.bias+0x2ce300);
    reset();setptr(context+0x110,1);rejected(0xff,5,owner.bias+0x2ce300); /* never dereference */
    reset();setptr(sensor+0xe8,owner.bias+0x8ab4c);rejected(0xff,5,owner.bias+0x2ce300);
    reset();assert(owned_stream_info_at(context,0xff,5,NULL,owner.bias+0x2ce300)==-3&&calls==0);checks++;
    reset();unsigned char out[12];assert(owned_stream_info_at(context,0x1ff,0x105,out,owner.bias+0x2ce300)==0&&calls==0);checks++; /* native low8 semantics */
    assert(stream_info_witnesses==4);
    printf("{\"format_bits\":256,\"native_forward_modes\":28,\"checks\":%u,\"exitcode\":0,\"sdk_called\":false,\"device_tested\":false}\n",checks);
    return 0;
}
