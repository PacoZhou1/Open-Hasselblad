# Fast read-only property groups. Setters still use the vendor interface.
s9_get() {
    # Fixed executable, command-line verb and typed reply. Keep the same
    # watchdog as a camera query, including during a service restart.
    ep_reply=$(timeout 2 "$S9_READ" "$1" 2>/dev/null) || return 1
    case "$ep_reply" in *[!0-9\ ]*|'') return 1;; esac
    set -- $ep_reply
    for ep_item; do
        case "$ep_item" in ''|*[!0-9]*|0?*|???????????*) return 1;; esac
    done
    return 0
}
s9_start_prefs() {
    [ ! -e "$GUARD_ORIG" ] || return 1
    pref_restore || return 1
    [ ! -e "$PREF_LEDGER" ] || return 1
    if s9_get entry;then
        set -- $ep_reply
        [ "$#" -eq 6 ] && [ "$1" = 0 ] && drive_flags_valid "debug_options = $2" &&
            drive_number "$3" && [ $(($3 & 64)) != 0 ] || return 1
        case "$4" in
            4) printf 'E_FocusModes_Afc(4)\n' > "$HOME_DIR/photo-focus-mode" || return 1;;
            *) field focus_mode > "$HOME_DIR/photo-focus-mode" || return 1;;
        esac
        case "$5" in 0) ep_orig=false;; 1) ep_orig=true;; *) return 1;; esac
        pref_store "$ep_orig" "$ep_orig" 0 || return 1
        log "s9_stock_snapshot drive=$6 af=$4"
        return 0
    fi
    log s9_pref_legacy
    drive_preflight && field focus_mode > "$HOME_DIR/photo-focus-mode" && pref_capture
}
s9_prepare_drive() {
    [ ! -e "$GUARD_ORIG" ] && entry_owner "$ep_service" && ! cancel_enter || return 1
    if ! s9_get drive; then log s9_drive_legacy;drive_prepare;return $?;fi
    set -- $ep_reply
    [ "$#" -eq 3 ] && drive_flags_valid "debug_options = $1" &&
        drive_number "$2" && [ $(($2 & 64)) != 0 ] || return 1
    case "$3" in 6) return 0;; [0123457]) ;; *) return 1;; esac
    entry_owner "$ep_service" && ! cancel_enter || return 1
    printf 'slow6:%s\n' "$3" > "$GUARD_ORIG.new" && mv "$GUARD_ORIG.new" "$GUARD_ORIG" || return 1
    log "drive_prepare original=$3"
    drive_write 6
}
s9_checked_arm() {
    ep_stage=$1
    entry_owner "$ep_service" && ! cancel_enter || return 1
    IFS= read -r ep_press < "$LIVE/fullpress" && [ "$ep_press" = 1 ] || return 1
    if ! s9_get keys; then log s9_arm_legacy; s9_arm "$ep_stage";return $?;fi
    set -- $ep_reply
    [ "$#" -eq 3 ] && drive_flags_valid "debug_options = $1" && [ "$2" = 6 ] || return 1
    entry_owner "$ep_service" && ! cancel_enter || return 1
    if [ "$ep_stage" = final ] && [ "$3" = 3 ];then return 0;fi
    timeout 3 odindb-send -s camera -p forward_input_events -- 3 >/dev/null 2>&1 || return 1
    if s9_get keys; then
        set -- $ep_reply
        [ "$#" -eq 3 ] && drive_flags_valid "debug_options = $1" && [ "$2:$3" = 6:3 ] && return 0
    fi
    s9_arm final
}
s9_put_intent() {
    entry_owner "$af_intent_pid" && ! cancel_enter || return 1
    case "$1:$2" in touch_tracking:false|arbitrary_tracking:false|focus_point:[0-9]*) ;; *) return 1;; esac
    timeout 3 odindb-send -s camera -p "$1" -- "$2" >> "$LOG" 2>&1
}
s9_check_intent() {
    if ! s9_get focus;then entry_intent_read final;return $?;fi
    set -- $ep_reply
    [ "$#" -eq 3 ] && [ "$1:$2" = 0:0 ] && [ "$3" = "$ep_clean" ] || return 1
    ep_touch=false;ep_arbitrary=false;ep_point=$3
    entry_owner "$af_intent_pid" && ! cancel_enter
}
