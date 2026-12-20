"""Time only entry operations already required by the restored session."""
def traced(s,one):
    if 'entry_stop_stock() {' not in s:return s
    # Shell builtins only. No new daemon, fork, query or wakeup.
    s=one(s,'live_view() {\n','''live_view() {
    if [ "${ENTERING:-0}" = 1 ];then
        log "enter_live_call value=$1 owner=${ep_service:-unknown}" || :
    fi
''')
    s=one(s,'entry_idle() {\n','''entry_idle() {
    if [ "${ENTERING:-0}" = 1 ];then
        log "enter_idle_wait kind=$1 owner=${ep_service:-unknown}" || :
    fi
''')
    s=one(s,'entry_read() {\n','''entry_read() {
    if [ "${ENTERING:-0}" = 1 ];then
        read -r x2v_query_start ignored_time < /proc/uptime || x2v_query_start=unknown
    fi
''')
    anchor='    ep_mask=0 ep_group= ep_live= ep_transport= ep_crop='
    return one(s,anchor,'''    if [ "${ENTERING:-0}" = 1 ];then
        log "enter_query_return owner=${ep_service:-unknown} start=$x2v_query_start" || :
    fi
'''+anchor)
