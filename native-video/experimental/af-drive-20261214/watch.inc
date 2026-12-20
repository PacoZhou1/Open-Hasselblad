# Reuse the regular AF status read. During VOT/menu the ordinary AF loop
# is suspended, not the need for protection. No extra focus requests.
drive_lost() {
    if same_owner && session_up && [ ! -e "$LIVE/video-afc.stop" ] && [ ! -e "$PROD/shutdown-requested" ]; then
        printf '%s\n' "$owner" > "$LIVE/drive-lost.tmp" &&
            mv -f "$LIVE/drive-lost.tmp" "$LIVE/drive-lost"
        log "DRIVE_GUARD_LOST reason=$1"
    fi
    return 1
}
watch_route() {
    wr_drive=; wr_keys=; wr_enabled=
    while read -r wr_k wr_eq wr_v; do
        [ "$wr_eq" = = ] || continue
        case "$wr_k" in
            drive_mode) wr_drive=$wr_v;;
            forward_input_events) wr_keys=$wr_v;;
            enabled_focus_modes) wr_enabled=$wr_v;;
        esac
    done <<X2V_ROUTE
$1
X2V_ROUTE
    if [ -n "$wr_drive" ] && [ "$wr_drive" != 'E_DriveModes_SlowBurst(6)' ]; then
        drive_lost drive; return 1
    fi
    if [ -n "$wr_drive" ] && [ "$wr_keys" = 'E_CameraKeyOption_Override(3)' ]; then
        wr_invalid=0; return 0
    fi
    # Tolerate a transient D-Bus read failure / the GUI rearming its route.
    wr_invalid=$((wr_invalid+1))
    [ "$wr_invalid" -lt 2 ] || { drive_lost route; return 1; }
    return 2
}
afc_available() {
    case "$wr_enabled" in
        *'('*')') aa_open='('; aa_mask=${wr_enabled##*"$aa_open"}; aa_mask=${aa_mask%?};;
        *) aa_mask=$wr_enabled;;
    esac
    drive_number "$aa_mask" && [ $((aa_mask & 4)) -ne 0 ]
}
wr_invalid=0
wr_other_at=0
afc_retry_at=0
