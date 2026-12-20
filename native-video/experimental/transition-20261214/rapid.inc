# Helpers used only by a guarded entry, after the native mode is identified.
# Do not cache a positive choice across a PID or graph change.
s9_arm() {
    drive_policy && entry_owner "$ep_service" || return 1
    if ! IFS= read -r ep_press < "$LIVE/fullpress" || [ "$ep_press" != 1 ];then return 1;fi
    ep_keys=$(timeout 2 odindb-send -s camera -p drive_mode,forward_input_events 2>/dev/null) || return 1
    ep_drive=0; ep_ack=0
    while IFS= read -r ep_line; do
        case "$ep_line" in
            'drive_mode = E_DriveModes_SlowBurst(6)') ep_drive=$((ep_drive+1));;
            'forward_input_events = E_CameraKeyOption_Override(3)') ep_ack=$((ep_ack+1));;
            'forward_input_events = E_CameraKeyOption_'*) ;;
            *) return 1;;
        esac
    done <<X2V_ARM
$ep_keys
X2V_ARM
    [ "$ep_drive" = 1 ] && ! cancel_enter || return 1
    if [ "$1" = final ] && [ "$ep_ack" = 1 ];then return 0;fi
    timeout 3 odindb-send -s camera -p forward_input_events -- 3 >/dev/null 2>&1 &&
        wait_field forward_input_events 'E_CameraKeyOption_Override\(3\)' 3
}

# The current receiver publishes compact JSON by rename. These four numeric
# fields are sufficient for a live proof, never for an exposure decision.
s9_status() {
    IFS= read -r ep_json 2>/dev/null < "$LIVE/status.json" || return 1
    case "$ep_json" in '{"schema":1,"token":'*'}') ;; *) return 1;; esac
    ep_a=${ep_json#*\"preview_seen\":}; ep_pv=${ep_a%%,*}
    ep_b=${ep_json#*\"raw_total\":}; ep_raw=${ep_b%%,*}
    ep_c=${ep_json#*\"seq_ack\":}; ep_ack=${ep_c%%,*}
    ep_d=${ep_json#*\"error\":}; ep_problem=${ep_d%%,*}
    for ep_num in "$ep_pv" "$ep_raw" "$ep_ack" "$ep_problem";do
        case "$ep_num" in ''|*[!0-9]*|???????????*) return 1;; esac
    done
    [ "$ep_problem" = 0 ]
}
s9_prepare() {
    # Only replace the time spent parsing seq/status; retain the same prep
    # and wait for its acknowledgement before requesting stock live view.
    IFS= read -r ep_seq 2>/dev/null < "$LIVE/seq" || return 1
    [ "$ep_seq" = 0 ] || return 1
    s9_status && [ "$ep_ack" = 0 ] || return 1
    printf '1\n' > "$LIVE/seq" &&
        printf '1 prep\n' > "$LIVE/command.tmp" &&
        mv "$LIVE/command.tmp" "$LIVE/command" || return 1
    entry_now; ep_end=$((ep_now+15))
    until s9_status && [ "$ep_ack" = 1 ];do
        cancel_enter && return 1
        entry_now; [ "$ep_now" -lt "$ep_end" ] && [ -d "/proc/$ep_service" ] || return 1
        sleep .05
    done
    log s9_prep_ack
}
s9_progress() {
    entry_now; ep_limit=$((ep_now+$2))
    while :; do
        cancel_enter && return 1
        if s9_status && [ "$ep_pv" -gt "$1" ] && [ "$ep_pv" -ge 3 ] && [ "$ep_raw" -gt "$ep_from" ];then
            entry_owner "$ep_service"; return $?
        fi
        entry_now; [ "$ep_now" -lt "$ep_limit" ] || return 1
        sleep .08
    done
}
s9_preview() {
    [ "$VIEW" = isp ] || return 0
    entry_owner "$ep_service" && s9_status && [ "$ep_raw" -gt 0 ] || return 1
    ep_from=$ep_raw
    log "s9_probe raw=$ep_from colour=$ep_pv"
    if s9_progress "$ep_pv" 1;then
        log "s9_colour raw=$ep_raw colour=$ep_pv"
        return 0
    fi
    s9_status && [ "$ep_pv" = 0 ] && [ "$TRIAL_VOT" = 1 ] &&
        [ -f "$LIVE/vot-session-up" ] && entry_owner "$ep_service" && ! cancel_enter || return 1
    log "s9_ml_request raw=$ep_raw colour=$ep_pv"
    timeout 5 odindb-send -s camera -m start_dcam_stream 2 >>"$LOG" 2>&1 || return 1
    s9_progress 0 4 || return 1
    log "s9_ml_active raw=$ep_raw colour=$ep_pv"
}
