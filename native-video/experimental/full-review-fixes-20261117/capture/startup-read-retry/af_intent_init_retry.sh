#!/system/bin/sh
# Candidate startup boundary, sourced by the video session after pref_capture,
# after the new owned service is ready, and before any live view / AF watcher.
# Caller supplies owned_pid(), pref_commit_request(), log(), and LOG.
# This file must never be used on the stock service or without the ledger.

af_intent_owner() {
    # The session's existing cancellation logic handles a concurrent photo,
    # power-off or reboot request. Never continue mutating during that handoff.
    af_intent_owner_reason=
    if command -v cancel_enter >/dev/null 2>&1 && cancel_enter; then
        af_intent_owner_reason=cancelled
        log "af_intent_owner_failed phase=${1:-unspecified} reason=cancelled expected=$af_intent_pid actual=not_checked"
        return 1
    fi
    af_intent_actual_pid=$(owned_pid)
    if [ "$af_intent_actual_pid" != "$af_intent_pid" ]; then
        af_intent_owner_reason=owner_changed
        log "af_intent_owner_failed phase=${1:-unspecified} reason=owner_changed expected=$af_intent_pid actual=${af_intent_actual_pid:-none}"
        return 1
    fi
    return 0
}
af_intent_decimal() {
    case "$1" in -*) af_intent_digits=${1#-};; *) af_intent_digits=$1;; esac
    case "$af_intent_digits" in ''|*[!0-9]*) return 1;; esac
    # Android mksh's test arithmetic is signed 32-bit. AWK represents every
    # possible uint32 focus point exactly, without overflowing that shell.
    awk -v n="$1" 'BEGIN { n+=0; exit(n < -2147483648 || n > 4294967295) }' 
}
af_intent_set() {
    af_intent_owner "set:$1" || return 1
    timeout 3 odindb-send -s camera -p "$1" -- "$2" >> "$LOG" 2>&1
}
af_intent_query() {
    af_intent_read_failure=; af_intent_query_rc=0; af_intent_values=
    af_intent_owner "query:$1" || { af_intent_read_failure=$af_intent_owner_reason; return 1; }
    af_intent_values=$(timeout "${2:-2}" odindb-send -s camera -p "$1" 2>/dev/null) || af_intent_query_rc=$?
    if [ "$af_intent_query_rc" != 0 ]; then
        case "$af_intent_query_rc" in 124) af_intent_read_failure=timeout;; *) af_intent_read_failure=query_error;; esac
        return 1
    fi
}
af_intent_value() {
    printf '%s\n' "$af_intent_values" | sed -n "s/^$1 = //p"
}
af_intent_query_af() {
    af_intent_status= af_intent_ff= af_intent_fe= af_intent_start= af_intent_stop=
    af_intent_values=
    af_intent_query af_status,find_focus_active,find_focus_extended_active,start_session_active,stop_session_active "${1:-2}" || return 1
    af_intent_status=$(af_intent_value af_status)
    af_intent_ff=$(af_intent_value find_focus_active)
    af_intent_fe=$(af_intent_value find_focus_extended_active)
    af_intent_start=$(af_intent_value start_session_active)
    af_intent_stop=$(af_intent_value stop_session_active)
    if [ -z "$af_intent_status" ] || [ -z "$af_intent_ff" ] || [ -z "$af_intent_fe" ] || [ -z "$af_intent_start" ] || [ -z "$af_intent_stop" ]; then
        af_intent_read_failure=missing_fields; return 1
    fi
    case "$af_intent_status" in E_AutoFocusStatus_*\(*\)) ;; *) af_intent_read_failure=invalid_status; return 1;; esac
    for af_intent_bool in "$af_intent_ff" "$af_intent_fe" "$af_intent_start" "$af_intent_stop"; do
        case "$af_intent_bool" in true|false) ;; *) af_intent_read_failure=invalid_bool; return 1;; esac
    done
}
# CLOCK_BOOTTIME centiseconds from procfs; no wall-clock/date dependence.
af_intent_clock_cs() {
    read af_intent_up af_intent_unused < /proc/uptime || return 1
    af_intent_now_cs=${af_intent_up%.*}${af_intent_up#*.}
    case "$af_intent_now_cs" in ''|*[!0-9]*) return 1;; esac
}
# Only this initial read is retried. No stop/set command is issued before a
# complete, valid AF snapshot; unknown never counts as idle. Query time plus
# bounded retry delay fits one five-second startup budget (max three reads).
af_intent_query_af_startup() {
    af_intent_startup_attempt=0
    af_intent_clock_cs || { log af_intent_startup_clock_failed; return 1; }
    af_intent_startup_deadline=$((af_intent_now_cs + 500))
    while [ "$af_intent_startup_attempt" -lt 3 ]; do
        af_intent_owner startup_before_query || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=$af_intent_owner_reason rc=owner"; return 1; }
        af_intent_clock_cs || return 1
        af_intent_remaining=$((af_intent_startup_deadline - af_intent_now_cs))
        # Integer timeout rounds down, so a final query cannot overrun the
        # shared deadline. A remaining fraction under one second is not used.
        [ "$af_intent_remaining" -ge 100 ] || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=budget_exhausted rc=budget"; return 1; }
        af_intent_query_seconds=$((af_intent_remaining / 100))
        [ "$af_intent_query_seconds" -le 2 ] || af_intent_query_seconds=2
        af_intent_startup_attempt=$((af_intent_startup_attempt + 1))
        if af_intent_query_af "$af_intent_query_seconds"; then
            af_intent_owner startup_accept_snapshot || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=$af_intent_owner_reason rc=owner"; return 1; }
            af_intent_clock_cs || return 1
            [ "$af_intent_now_cs" -lt "$af_intent_startup_deadline" ] || { log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=budget_exhausted rc=budget"; return 1; }
            log "af_intent_startup_read_ok attempt=$af_intent_startup_attempt"
            return 0
        fi
        log "af_intent_startup_read_failed attempt=$af_intent_startup_attempt type=$af_intent_read_failure rc=$af_intent_query_rc raw=$(printf '%.512s' "$af_intent_values" | tr '\n' ';')"
        case "$af_intent_read_failure" in cancelled|owner_changed) return 1;; esac
        af_intent_clock_cs || return 1
        [ "$af_intent_startup_attempt" -lt 3 ] && [ $((af_intent_startup_deadline - af_intent_now_cs)) -ge 110 ] || return 1
        sleep .1
    done
    return 1
}
af_intent_is_idle() {
    [ "$af_intent_status" = 'E_AutoFocusStatus_Idle(1)' ] &&
    [ "$af_intent_ff" = false ] && [ "$af_intent_fe" = false ] &&
    [ "$af_intent_start" = false ] && [ "$af_intent_stop" = false ]
}
af_intent_clear_at_entry() {
    af_intent_pid=$1
    case "$af_intent_pid" in ''|*[!0-9]*) log "af_intent_invalid_owner phase=entry"; return 1;; esac
    af_intent_owner pre_ledger || return 1
    # Record the original/expected preference durably before native changes.
    # The existing boot/photo recovery owns restoring the original value.
    pref_commit_request arm false || { log af_intent_ledger_failed; return 1; }
    af_intent_owner post_ledger || return 1
    # A newly-created service normally has no AF session. Its stop_session
    # returns "Ignore stop session / Canceled" rather than a success result.
    # Only request a stop when the native state or a method is not idle.
    af_intent_query_af_startup || { log af_intent_af_read_failed; return 1; }
    if af_intent_is_idle; then
        log af_intent_already_idle
    else
        af_intent_owner before_stop || return 1
        af_intent_rc=0
        timeout 3 odindb-send -s camera -m stop_session >> "$LOG" 2>&1 || af_intent_rc=$?
        af_intent_n=0
        while [ "$af_intent_n" -lt 10 ]; do
            af_intent_owner stop_confirmation || return 1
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
        af_intent_owner clear_confirmation || return 1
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
