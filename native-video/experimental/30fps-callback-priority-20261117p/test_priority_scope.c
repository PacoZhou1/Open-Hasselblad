#include <stdint.h>
#include <errno.h>
#include <sys/types.h>
#include <sys/resource.h>
#include <stdarg.h>
#include <assert.h>
static long fake_syscall(long number,...);
static int fake_setpriority(int which,id_t tid,int nice);
#define X2V_PRIORITY_SYSCALL fake_syscall
#define X2V_PRIORITY_SET fake_setpriority
#include "priority_scope.h"
static int nice_now,fail_read,fail_apply,fail_restore,sets,reads;
static long fake_syscall(long number,...)
{
    assert(number==SYS_getpriority);va_list args;va_start(args,number);
    assert(va_arg(args,int)==PRIO_PROCESS);assert(va_arg(args,int)==77);va_end(args);reads++;
    if(fail_read){errno=ESRCH;return -1;}
    return 20-nice_now;
}
static int fake_setpriority(int which,id_t tid,int nice)
{
    assert(which==PRIO_PROCESS&&tid==77);sets++;
    if((nice==-8&&fail_apply)||(nice!=-8&&fail_restore)){errno=EPERM;return -1;}
    nice_now=nice;return 0;
}
static struct priority_evidence evidence;
static void initial(int nice)
{
    nice_now=nice;fail_read=fail_apply=fail_restore=sets=reads=0;evidence.boost_enabled=1;
}
int main(int argc,char**argv)
{
    assert(argc==2);priority_reset(&evidence);struct priority_scope s;int n=0;
    assert(priority_decode_raw(1,&n)&&n==19);assert(priority_decode_raw(40,&n)&&n==-20);
    assert(!priority_decode_raw(0,&n)&&!priority_decode_raw(41,&n)&&!priority_decode_raw(-1,&n));
    initial(0);errno=E2BIG;priority_enter(&evidence,&s,77);assert(errno==E2BIG&&nice_now==-8&&s.original_nice==0);
    errno=EIO;priority_leave(&evidence,&s);assert(errno==EIO&&nice_now==0&&sets==2&&reads==2);
    assert((s.flags&(PP_APPLIED|PP_RESTORED))==(PP_APPLIED|PP_RESTORED));
    for(int i=-8;i>=-20;i-=12){initial(i);priority_enter(&evidence,&s,77);priority_leave(&evidence,&s);assert(nice_now==i&&!sets&&(s.flags&PP_ALREADY_HIGH));}
    initial(0);fail_read=1;priority_enter(&evidence,&s,77);priority_leave(&evidence,&s);assert(!sets&&s.read_error==ESRCH);
    initial(0);fail_apply=1;priority_enter(&evidence,&s,77);priority_leave(&evidence,&s);assert(nice_now==0&&sets==1&&s.apply_error==EPERM);
    initial(0);priority_enter(&evidence,&s,77);fail_restore=1;errno=ENOENT;priority_leave(&evidence,&s);assert(errno==ENOENT&&nice_now==-8&&s.restore_error==EPERM&&(s.flags&PP_RESTORE_FAILED));
    initial(0);priority_enter(&evidence,&s,77);nice_now=5;priority_leave(&evidence,&s);assert(nice_now==5&&sets==1&&(s.flags&PP_CONFLICT));
    initial(0);priority_enter(&evidence,&s,77);fail_read=1;priority_leave(&evidence,&s);assert(sets==1&&s.restore_error==ESRCH&&(s.flags&PP_RESTORE_FAILED));
    initial(0);evidence.boost_enabled=0;priority_enter(&evidence,&s,77);priority_leave(&evidence,&s);assert(nice_now==0&&!sets&&(s.flags&PP_DISABLED));
    for(unsigned i=1;i<4;i++){initial(0);priority_pool_setup(&evidence,i,77);assert(atomic_load(&evidence.pool_nice[i])==-8&&!atomic_load(&evidence.pool_set_error[i])&&!atomic_load(&evidence.pool_read_error[i]));}
    initial(0);priority_reset(&evidence);assert(atomic_load(&evidence.pool_nice[1])==-8);
    uint64_t start[4]={2000,3000,4000,5000},end[4]={12000,23000,34000,45000};
    for(unsigned i=0;i<PRIORITY_CAPACITY+17;i++) {
        struct priority_record*r=priority_record_begin(&evidence,i,1000000+i,i);
        if(i<PRIORITY_CAPACITY) {
            assert(r);priority_capture_times(r,1000,start,end,33000);
            assert(r->part_start_us[3]==4&&r->part_us[0]==10&&r->part_us[3]==40&&r->owner_wait_us==33);
            priority_enter(&evidence,&s,77);priority_leave(&evidence,&s);priority_record_end(r,&s);
            assert(atomic_load(&r->commit));
        } else assert(!r);
    }
    assert(priority_interval(0,1)==UINT32_MAX&&priority_interval(2,1)==UINT32_MAX);
    assert(atomic_load(&evidence.reserved)==1041&&atomic_load(&evidence.overflow)==17);
    assert(!priority_save(&evidence,argv[1],123,7));
    printf("{\"groups\":4,\"priority_success_skip_fail_conflict_off\":true,\"errno_preserved\":true,\"pool_readback\":true,\"records\":1024,\"overflow_rejected\":17,\"record_bytes\":%zu,\"exitcode\":0}\n",sizeof(struct priority_record));
    return 0;
}
