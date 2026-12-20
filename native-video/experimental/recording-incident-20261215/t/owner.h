/* Receiver ownership, not a lock. The launch shell execs the camera service
 * in-place. Its separately executed helpers must never initialise this recorder,
 * arm another receiver, or replace the real service's status/error packet. */
#ifndef X2V_CAPTURE_OWNER_H
#define X2V_CAPTURE_OWNER_H
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <errno.h>
static int x2v_capture_owner(void) {
    const char *owner=getenv("X2V_CAPTURE_OWNER");
    const char *list=getenv("X2V_SESSION_LIBS");
    const char *active=getenv("LD_PRELOAD");
    char self[24];
    int n=snprintf(self,sizeof self,"%u",(unsigned)getpid());
    if(n<1 || n>=(int)sizeof self || !owner || strcmp(self,owner)) return 0;
    /* No changes to any foreign loader configuration. Only release the
     * exact private list supplied to this one exec after its libraries load.
     * This does not unload anything from the current service. */
    if(!list || !*list || !active || strcmp(list,active))return 0;
    if(unsetenv("LD_PRELOAD") || unsetenv("X2V_SESSION_LIBS") ||
       unsetenv("X2V_CAPTURE_OWNER")) return 0;
    return getenv("LD_PRELOAD")==NULL && getenv("X2V_CAPTURE_OWNER")==NULL;
}
#endif
