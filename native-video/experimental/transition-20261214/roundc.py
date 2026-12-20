"""Remove diagnostic-only process launches and rate-limit idle work, not readiness checks."""
import rapid
from patch import one

def session(base):
    s=rapid.session(base)
    # No diagnostic-only GetError on every successful command. Check actual
    # postconditions through the same required camera reads; keep old paths
    # on failure, rollback, wake-up and shutdown.
    mark='        log "op set_live_view $1 rc=$rc err=$(err)'
    s=one(s,mark,'''        if [ "$ENTERING" = 1 ] && [ "$rc" = 0 ];then
            log "op set_live_view $1 rc=0"; return 0
        fi
'''+mark)
    s=one(s,'    log "op_ok $* err=$(err)"','''    if [ "$ENTERING" = 1 ];then log "op_ok $*"
    else log "op_ok $* err=$(err)";fi''')
    # Permit a zero-colour diagnosis only with a running RAW producer and
    # a freshly confirmed, still-empty colour plane. A slow producer falls
    # back to the original full timeout, never to an early re-start.
    s=one(s,'        entry_now; [ "$ep_now" -lt "$ep_limit" ] || return 1',
          '''        if [ "$1" = 0 ] && [ "$2" = 1 ] && [ "$ep_from" -ge 12 ] &&
           [ "$ep_pv" = 0 ] && [ "$ep_raw" -ge $((ep_from+6)) ];then return 1;fi
        entry_now; [ "$ep_now" -lt "$ep_limit" ] || return 1''')
    s=one(s,'    log "enter_ok fps_lines=$(grep -c X2V_SOURCE_FPS "$HOME_DIR/service.log")"',
          '''    log "enter_ok fps=$FPS"''')
    return s

def supervisor(base):
    s=rapid.supervisor(base)
    org=next(i for i in s.splitlines() if i.startswith("    bg sh -c 'timeout 3 odindb-send -s system -p temperature_status"))
    s=one(s,org,'''    if [ "$JOB_KIND" = enter ];then
    bg sh -c '
        : > "$1"; : > "$2"
        status=$(timeout 3 odindb-send -s system -p system_state,debug_options,temperature_status 2>/dev/null) || exit 1
        while IFS= read -r line;do
            case "$line" in
              "temperature_status = "*) echo "$line" > "$2";;
              "debug_options = "*|"system_state = "*) echo "$line" >> "$1";;
            esac
        done <<S9SYS
$status
S9SYS
    ' x2v "$RUN/system_state" "$RUN/temperature"
    else
'''+org+'\n    fi')
    return s
