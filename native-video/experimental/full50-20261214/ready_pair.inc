/* G50: one submit owner; collection frees a pair and broadcasts e->cv.
 * e->mu is held across selection and reservation. Do not sync a statistics
 * plane before we have somewhere to put the result. Never hold the mutex
 * across cache maintenance or a hardware call. A timeout leaves input
 * ownership exactly as it was on entry; only that case may be retried. */
static int ready_pair_locked(struct prr_enc *e)
{
    struct timespec until;
    int pending=0,rc=0;
    for (;;) {
        for (int i=0;i<e->cfg.stream_slots;i++)
            if (!e->st[i].busy) return i;
        if (rc) return -1;
        if (!pending) {
            if (clock_gettime(CLOCK_REALTIME,&until)) return -1;
            until.tv_nsec+=8000000L;
            if (until.tv_nsec>=1000000000L) {
                until.tv_nsec-=1000000000L;
                until.tv_sec++;
            }
            pending=1;
        }
        rc=pthread_cond_timedwait(&e->cv,&e->mu,&until);
        /* Recheck while locked even if a release raced with expiration. */
    }
}
