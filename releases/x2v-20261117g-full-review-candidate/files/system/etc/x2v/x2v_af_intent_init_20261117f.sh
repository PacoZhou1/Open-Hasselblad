#!/system/bin/sh
# Candidate startup boundary, sourced by the video session after pref_capture,
# after the new owned service is ready, and before any live view / AF watcher.
# Caller supplies owned_pid(), pref_commit_request(), log(), and LOG.
# This file must never be used on the stock service or without the ledger.

af_intent_owner() {
    # The session's existing cancellation logic handles a concurrent photo,
    # power-off or reboot request. Never continue mutating during that handoff.
    if command -v cancel_enter >/dev/null 2>&1 && cancel_enter; then return 1; fi
    [ "$(owned_pid)" = "$af_intent_pid" ]
}
af_intent_decimal() {
    case "$1" in -*) af_intent_digits=${1#-};; *) af_intent_digits=$1;; esac
    case "$af_intent_digits" in ''|*[!0-9]*) return 1;; esac
    # Android mksh's test arithmetic is signed 32-bit. AWK represents every
    # possible uint32 focus point exactly, without overflowing that shell.
    awk -v n="$1" 'BEGIN { n+=0; exit(n < -2147483648 || n > 4294967295) }' 
}
af_intent_set() {
    af_intent_owner || return 1
    timeout 3 odindb-send -s camera -p "$1" -- "$2" >> "$LOG" 2>&1
}
af_intent_query() {
    af_intent_owner || return 1
    af_intent_values=$(timeout 2 odindb-send -s camera -p "$1" 2>/dev/null) || return 1
}
af_intent_value() {
    printf '%s\n' "$af_intent_values" | sed -n "s/^$1 = //p"
}
af_intent_query_af() {
    af_intent_status= af_intent_ff= af_intent_fe= af_intent_start= af_intent_stop=
    af_intent_values=
    af_intent_query af_status,find_focus_active,find_focus_extended_active,start_session_active,stop_session_active || return 1
    af_intent_status=$(af_intent_value af_status)
    af_intent_ff=$(af_intent_value find_focus_active)
    af_intent_fe=$(af_intent_value find_focus_extended_active)
    af_intent_start=$(af_intent_value start_session_active)
    af_intent_stop=$(af_intent_value stop_session_active)
    case "$af_intent_status" in E_AutoFocusStatus_*\(*\)) ;; *) return 1;; esac
    for af_intent_bool in "$af_intent_ff" "$af_intent_fe" "$af_intent_start" "$af_intent_stop"; do
        case "$af_intent_bool" in true|false) ;; *) return 1;; esac
    done
}
af_intent_is_idle() {
    [ "$af_intent_status" = 'E_AutoFocusStatus_Idle(1)' ] &&
    [ "$af_intent_ff" = false ] && [ "$af_intent_fe" = false ] &&
    [ "$af_intent_start" = false ] && [ "$af_intent_stop" = false ]
}
af_intent_clear_at_entry() {
    af_intent_pid=$1
    case "$af_intent_pid" in ''|*[!0-9]*) return 1;; esac
    af_intent_owner || return 1
    # Record the original/expected preference durably before native changes.
    # The existing boot/photo recovery owns restoring the original value.
    pref_commit_request arm false || { log af_intent_ledger_failed; return 1; }
    af_intent_owner || return 1
    # A newly-created service normally has no AF session. Its stop_session
    # returns "Ignore stop session / Canceled" rather than a success result.
    # Only request a stop when the native state or a method is not idle.
    af_intent_query_af || { log af_intent_af_read_failed; return 1; }
    if af_intent_is_idle; then
        log af_intent_already_idle
    else
        af_intent_owner || return 1
        af_intent_rc=0
        timeout 3 odindb-send -s camera -m stop_session >> "$LOG" 2>&1 || af_intent_rc=$?
        af_intent_n=0
        while [ "$af_intent_n" -lt 10 ]; do
            af_intent_owner || return 1
            if af_intent_query_af && af_intent_is_idle; then break; fi
            af_intent_n=$((af_intent_n+1)); sleep .1
        done
        [ "$af_intent_n" -lt 10 ] || { log af_intent_stop_unconfirmed; return 1; }
        [ "$af_intent_rc" = 0 ] || log "af_intent_stop_rc=$af_intent_rc readback_idle"
    fi
    af_intent_query touch_tracking,arbitrary_tracking,focus_point || return 1
    af_intent_touch=$(af_intent_value touch_tracking)
    af_intent_arb=$(af_intent_value arbitrary_tracking)
    af_intent_point=$(af_intent_value focus_point)
    case "$af_intent_touch:$af_intent_arb" in true:true|true:false|false:true|false:false) ;;
      *) log af_intent_invalid_flags; return 1;; esac
    af_intent_decimal "$af_intent_point" || { log af_intent_invalid_point; return 1; }
    # Match the existing loss cleanup: clear both tracking flags and the two
    # touch-origin bits, keeping the user's original focus coordinates.
    [ "$af_intent_touch" = false ] || af_intent_set touch_tracking false || return 1
    af_intent_clean_point=$((af_intent_point & 1073741823))
    [ "$af_intent_point" = "$af_intent_clean_point" ] || af_intent_set focus_point "$af_intent_clean_point" || return 1
    [ "$af_intent_arb" = false ] || af_intent_set arbitrary_tracking false || return 1
    af_intent_n=0
    while [ "$af_intent_n" -lt 10 ]; do
        af_intent_owner || return 1
        af_intent_values=
        af_intent_query touch_tracking,arbitrary_tracking,focus_point || true
        af_intent_touch=$(af_intent_value touch_tracking)
        af_intent_arb=$(af_intent_value arbitrary_tracking)
        af_intent_point=$(af_intent_value focus_point)
        if [ "$af_intent_touch" = false ] && [ "$af_intent_arb" = false ] &&
           af_intent_decimal "$af_intent_point" &&
           [ "$((af_intent_point & 3221225472))" = 0 ]; then
            log af_intent_entry_cleared
            return 0
        fi
        af_intent_n=$((af_intent_n+1)); sleep .1
    done
    log af_intent_clear_unconfirmed
    return 1
}
