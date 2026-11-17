#ifndef X2V_MF_GUARD_POLICY_H
#define X2V_MF_GUARD_POLICY_H
/* The retained child graph is owned by the lifetime of one video source.
 * The public ML Worker is still stopped/restarted by the native service.
 * A caller from explicit teardown must forward the real stop. */
enum x2v_decision { X2V_FORWARD=0, X2V_HOLD=1 };
static inline enum x2v_decision x2v_policy_stop(int target_video, int primary_child, int same_started_engine, int allow_stop) {
    return target_video && primary_child && same_started_engine && !allow_stop ? X2V_HOLD : X2V_FORWARD;
}
static inline enum x2v_decision x2v_policy_start(int target_video, int primary_child, int same_retained_engine, int allow_stop) {
    return target_video && primary_child && same_retained_engine && !allow_stop ? X2V_HOLD : X2V_FORWARD;
}
#endif
