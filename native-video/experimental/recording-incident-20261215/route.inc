# Only a fresh, affirmative route grants admission. A missing D-Bus reply
# never counts as evidence that drive, focus mode or forwarding changed.
state_reader=/system/bin/x2v_s9state_f09b20cb
wr_missing_since=
wr_reported=0
wr_invalid=0
wr_incomplete=0
lost_if_current() {
    same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ] &&
        [ ! -e "$PROD/shutdown-requested" ] || return 1
    drive_lost "$1";return 1
}
wr_clear() {
    if [ "$wr_reported" = 1 ];then log "ROUTE_RECOVERED via=$1";fi
    wr_reported=0;wr_missing_since=;wr_invalid=0
    return 0
}
wr_unknown() {
    now
    if [ -z "$wr_missing_since" ];then
        wr_missing_since=$NOW
        log "ROUTE_UNREADABLE context=$context result=$wr_status";wr_reported=1
    fi
    # Finite loss-of-observability handling. No additional focus request
    # or start permit while the route is unknown. Fail closed if sustained.
    if [ $((NOW-wr_missing_since)) -ge 10 ];then
        lost_if_current observability_timeout;return 1
    fi
    return 2
}
wr_bad_key() {
    wr_invalid=$((wr_invalid+1))
    log "ROUTE_MISMATCH forward=$1 count=$wr_invalid"
    [ "$wr_invalid" -lt 2 ] || { lost_if_current route;return 1; }
    return 2
}
watch_route() {
    wr_drive=;wr_keys=;wr_enabled=;wr_count=0;wr_seen=0;wr_incomplete=0
    wr_status=$2
    if [ "$wr_status" = 0 ];then
        while read -r wr_k wr_eq wr_v; do
            [ "$wr_eq" = = ] || continue
            case "$wr_k" in
             drive_mode) wr_drive=$wr_v;wr_count=$((wr_count+1));;
             forward_input_events) wr_keys=$wr_v;wr_seen=$((wr_seen+1));;
             enabled_focus_modes) wr_enabled=$wr_v;;
            esac
        done <<X2V_ROUTE
$1
X2V_ROUTE
        if [ "$wr_count" = 1 ];then
            case "$wr_drive" in
                'E_DriveModes_SlowBurst(6)')
                    if [ "$wr_seen" = 1 ];then
                        case "$wr_keys" in
                            'E_CameraKeyOption_Override(3)') wr_clear focus;return 0;;
                            E_CameraKeyOption_*'('[012]')') wr_bad_key "$wr_keys";return $?;;
                        esac
                    fi;;
                E_DriveModes_*'('[0123457]')') lost_if_current drive;return 1;;
            esac
        fi
    fi
    wr_incomplete=1
    same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ] &&
        [ ! -e "$PROD/shutdown-requested" ] || return 1
    wr_fresh=$(timeout 2 "$state_reader" keys 2>/dev/null) || { wr_unknown; return $?; }
    same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ] &&
        [ ! -e "$PROD/shutdown-requested" ] || return 1
    case "$wr_fresh" in ''|*[!0-9\ ]*) wr_unknown;return $?;;esac
    set -- $wr_fresh
    if [ "$#" != 3 ] || ! drive_number "$1" || ! drive_number "$2" || ! drive_number "$3";then
        wr_unknown; return $?
    fi
    if [ $(($1 & 2097152)) != 0 ];then lost_if_current policy; return 1;fi
    if [ "$2" != 6 ];then lost_if_current drive; return 1;fi
    if [ "$3" != 3 ];then wr_bad_key "$3";return $?;fi
    if [ "$wr_reported" = 0 ];then log "ROUTE_VERIFIED_SEPARATELY result=$wr_status";fi
    wr_clear keys
    return 0
}
