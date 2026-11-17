#ifndef X2V_RATE_GUARD_SCOPE_H
#define X2V_RATE_GUARD_SCOPE_H
#include <string.h>
static inline int x2v_rate_pair(const char *g,const char *a) {
 return g && a && ((!strcmp(g,"mode21-c24") && !strcmp(a,"mode21-c-24fps")) ||
                   (!strcmp(g,"mode21-c25") && !strcmp(a,"mode21-c-25fps")) ||
                   (!strcmp(g,"mode21-d30") && !strcmp(a,"mode21-d-30fps")));
}
#endif
