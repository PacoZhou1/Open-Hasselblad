/* Only the dedicated submit thread sets or reads this pointer. Off-thread
 * completion merely updates the independent packet counters below. */
static struct g50_clock *g50_submission;
static _Atomic unsigned g50_calls[3],g50_errors[3],g50_hal_rc;
static inline uint64_t g50_cpu(void) {
    struct timespec t;
    return clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t)?0:(uint64_t)t.tv_sec*1000000000ull+t.tv_nsec;
}
void g50_submit_begin(uint64_t pts) {
    (void)pts;
    G50_T(g50_submission,8,now_ns());
    G50_T(g50_submission,11,g50_cpu());
}
void g50_packet(int dir,int rc,unsigned length) {
    (void)length;
    atomic_fetch_add(&g50_calls[dir],1);
    if(rc) atomic_fetch_add(&g50_errors[dir],1);
}
void g50_sync_end(int rc) {
    G50_T(g50_submission,9,now_ns());
    G50_T(g50_submission,12,g50_cpu());
    g50_packet(0,rc,0);
}
void g50_hal_end(int rc) {
    G50_T(g50_submission,10,now_ns());
    G50_T(g50_submission,13,g50_cpu());
    if(rc)atomic_fetch_add(&g50_hal_rc,1);
}
static void g50_summary(void) {
    fprintf(stderr,"X2V_G50 sync in=%u/%u get=%u/%u put=%u/%u hal_nonzero=%u\n",
        atomic_load(&g50_errors[0]),atomic_load(&g50_calls[0]),
        atomic_load(&g50_errors[1]),atomic_load(&g50_calls[1]),
        atomic_load(&g50_errors[2]),atomic_load(&g50_calls[2]),
        atomic_load(&g50_hal_rc));
}
