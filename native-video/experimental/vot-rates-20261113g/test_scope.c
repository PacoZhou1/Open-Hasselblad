#include <assert.h>
#include "scope.h"
#include "policy.h"
int main(void) {
assert(x2v_rate_pair("mode21-c24","mode21-c-24fps"));
assert(x2v_rate_pair("mode21-c25","mode21-c-25fps"));
assert(x2v_rate_pair("mode21-d30","mode21-d-30fps"));
assert(!x2v_rate_pair("mode21-c24","mode21-c-25fps"));
assert(!x2v_rate_pair("mode21-c24","mode21-d-30fps"));
assert(!x2v_rate_pair("mode21-c25","mode21-c-24fps"));
assert(!x2v_rate_pair("mode21-c25","mode21-d-30fps"));
assert(!x2v_rate_pair("mode21-d30","mode21-c-24fps"));
assert(!x2v_rate_pair("mode21-d30","mode21-c-25fps"));
assert(!x2v_rate_pair(0,0));
assert(!x2v_rate_pair("mode21-c30","mode21-c-30fps"));
assert(x2v_policy_stop(0,0,0,0)==X2V_FORWARD);
assert(x2v_policy_start(0,0,0,0)==X2V_FORWARD);
assert(x2v_policy_stop(0,0,0,1)==X2V_FORWARD);
assert(x2v_policy_start(0,0,0,1)==X2V_FORWARD);
assert(x2v_policy_stop(0,0,1,0)==X2V_FORWARD);
assert(x2v_policy_start(0,0,1,0)==X2V_FORWARD);
assert(x2v_policy_stop(0,0,1,1)==X2V_FORWARD);
assert(x2v_policy_start(0,0,1,1)==X2V_FORWARD);
assert(x2v_policy_stop(0,1,0,0)==X2V_FORWARD);
assert(x2v_policy_start(0,1,0,0)==X2V_FORWARD);
assert(x2v_policy_stop(0,1,0,1)==X2V_FORWARD);
assert(x2v_policy_start(0,1,0,1)==X2V_FORWARD);
assert(x2v_policy_stop(0,1,1,0)==X2V_FORWARD);
assert(x2v_policy_start(0,1,1,0)==X2V_FORWARD);
assert(x2v_policy_stop(0,1,1,1)==X2V_FORWARD);
assert(x2v_policy_start(0,1,1,1)==X2V_FORWARD);
assert(x2v_policy_stop(1,0,0,0)==X2V_FORWARD);
assert(x2v_policy_start(1,0,0,0)==X2V_FORWARD);
assert(x2v_policy_stop(1,0,0,1)==X2V_FORWARD);
assert(x2v_policy_start(1,0,0,1)==X2V_FORWARD);
assert(x2v_policy_stop(1,0,1,0)==X2V_FORWARD);
assert(x2v_policy_start(1,0,1,0)==X2V_FORWARD);
assert(x2v_policy_stop(1,0,1,1)==X2V_FORWARD);
assert(x2v_policy_start(1,0,1,1)==X2V_FORWARD);
assert(x2v_policy_stop(1,1,0,0)==X2V_FORWARD);
assert(x2v_policy_start(1,1,0,0)==X2V_FORWARD);
assert(x2v_policy_stop(1,1,0,1)==X2V_FORWARD);
assert(x2v_policy_start(1,1,0,1)==X2V_FORWARD);
assert(x2v_policy_stop(1,1,1,0)==X2V_HOLD);
assert(x2v_policy_start(1,1,1,0)==X2V_HOLD);
assert(x2v_policy_stop(1,1,1,1)==X2V_FORWARD);
assert(x2v_policy_start(1,1,1,1)==X2V_FORWARD);
return 0;}
