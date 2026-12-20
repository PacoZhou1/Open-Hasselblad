"""Fast record gate. Never emulate a lens/shutter event; never skip the final readback."""
from patch import one
from typed import READER

def shorten(s):
    # One typed property reply, with the original text path only for transports
    # that cannot read that group. A mismatched reply is never retried as OK.
    start=s.index('    drive_policy & check_policy=$!')
    end=s.index('    if [ "$guard_failed" = 1 ]',start)
    old=s[start:end]
    assert 'rec_route & check_route=' in old
    s=s[:start]+'''    quick_route() {
        if reply=$(timeout 2 @READ@ keys 2>/dev/null); then
            case "$reply" in *[!0-9\\ ]*|'') return 1;; esac
            set -- $reply
            [ "$#" = 3 ] && [ "$2:$3" = 6:3 ] && drive_flags_valid "debug_options = $1"
        else
            drive_policy && rec_route
        fi
    }
    quick_route & check_route=$!
    d=$(x2v_new_prr_dir) || d=""
    log record_slot_ready
    guard_failed=0
    wait "$check_route" || guard_failed=1
    [ ! -e "$LIVE/drive-lost" ] || guard_failed=1
'''.replace('@READ@',READER)+s[end:]
    # Avoid waiting an entire two-second maintenance tick before the first
    # receipt. Keep all power, thermal, storage, USB and shutdown gates running.
    s=one(s,'    if [ $((NOW - CHECK_T)) -ge 2 ]; then',
        '''    if [ $((NOW - CHECK_T)) -ge 2 ] && {
        [ "$JOB_KIND" != rec ] || [ "$FIRST_FRAME_LOGGED" = 1 ] ||
        [ $((NOW - CHECK_T)) -ge 3 ]; }; then''')
    s=one(s,'    if [ "$phase" = starting ] || { [ "$DESIRED" = video ] &&',
        '''    if [ "$phase" = starting ] && [ "$CODEC" = prores_raw ] &&
       [ "$JOB_KIND" = rec ] && [ "$FIRST_FRAME_LOGGED" = 0 ]; then
        sleep 0.04
        # No new writer. Reuse publish's PID + ack + codec + written > 0
        # proof to pick up a receipt that arrived during the sleep.
        [ -f "$RUN/shutdown-requested" ] || publish
    elif [ "$phase" = starting ] || { [ "$DESIRED" = video ] &&''')
    return s
