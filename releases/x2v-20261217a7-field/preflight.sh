#!/system/bin/sh
set -eu
# X2D II 1.3.16.2. Separate the OEM fast-capture gate from key forwarding.
# Only drive_prepare may change the drive during entry. Never re-write a
# changed photo selection on re-check. Never modify system debug options.
GUARD_ORIG=/blackbox/x2v-native-20261011/video/drive-before-video
drive_read() {
    dg_line=$(timeout 2 odindb-send -s camera -p drive_mode 2>/dev/null) || return 1
    case "$dg_line" in
        'drive_mode = E_DriveModes_Single(0)') dg_value=0;;
        'drive_mode = E_DriveModes_Continuous(1)') dg_value=1;;
        'drive_mode = E_DriveModes_SelfTimer(2)') dg_value=2;;
        'drive_mode = E_DriveModes_Interval(3)') dg_value=3;;
        'drive_mode = E_DriveModes_ExposureBracketing(4)') dg_value=4;;
        'drive_mode = E_DriveModes_FocusBracketing(5)') dg_value=5;;
        'drive_mode = E_DriveModes_SlowBurst(6)') dg_value=6;;
        'drive_mode = E_DriveModes_MultiShot(7)') dg_value=7;;
        *) return 1;;
    esac
}
drive_write() {
    timeout 2 odindb-send -s camera -p drive_mode -- "$1" >/dev/null 2>&1 || return 1
    dg_retry=0
    while [ "$dg_retry" -lt 5 ]; do
        drive_read && [ "$dg_value" = "$1" ] && return 0
        sleep .1; dg_retry=$((dg_retry+1))
    done
    return 1
}
drive_number() {
    case "$1" in ''|*[!0-9]*|0?*|???????????*) return 1;; esac
    [ "$1" -le 2147483647 ] || return 1
}
drive_policy() {
    dg_opts=$(timeout 2 odindb-send -s system -p debug_options 2>/dev/null) || return 1
    drive_flags_valid "$dg_opts"
}
drive_flags_valid() {
    dg_opts=$1
    case "$dg_opts" in
        'debug_options = '*) dg_flags=${dg_opts#'debug_options = '};;
        *) return 1;;
    esac
    case "$dg_flags" in
        *EnableFastCaptureWithSlowBurst*) return 1;;
        *'
'*) return 1;;
        *'('*) dg_open='('; dg_label=${dg_flags%%"$dg_open"*}
            case "$dg_label" in *[!A-Za-z0-9_]* ) return 1;; esac
            dg_flags=${dg_flags#*"$dg_open"}
            case "$dg_flags" in *')') dg_flags=${dg_flags%?};; *) return 1;; esac;;
    esac
    drive_number "$dg_flags" && [ $((dg_flags & 2097152)) -eq 0 ]
}
drive_guard() {
    drive_policy && drive_read && [ "$dg_value" = 6 ]
}
drive_preflight() {
    drive_policy || { log drive_policy_unconfirmed; return 1; }
    dg_modes=$(timeout 2 odindb-send -s camera -p enabled_drive_modes 2>/dev/null) || return 1
    case "$dg_modes" in
        'enabled_drive_modes = '*) dg_bits=${dg_modes#'enabled_drive_modes = '};;
        *) return 1;;
    esac
    drive_number "$dg_bits" && [ $((dg_bits & 64)) -ne 0 ]
}
drive_prepare() {
    [ ! -e "$GUARD_ORIG" ] && drive_preflight && drive_read || return 1
    [ "$dg_value" != 6 ] || return 0
    printf 'slow6:%s\n' "$dg_value" > "$GUARD_ORIG.new" &&
        mv -f "$GUARD_ORIG.new" "$GUARD_ORIG" || return 1
    log "drive_prepare original=$dg_value"
    drive_write 6
}
drive_restore() {
    [ -f "$GUARD_ORIG" ] || return 0
    IFS= read -r dg_orig < "$GUARD_ORIG" || return 1
    case "$dg_orig" in
        slow6:[0123457]) dg_orig=${dg_orig#slow6:}; dg_guard=6;;
        [0134567]) dg_guard=2;; # legacy 13b journal
        *) return 1;;
    esac
    drive_read || return 1
    if [ "$dg_value" = "$dg_guard" ]; then drive_write "$dg_orig" || return 1; fi
    log "drive_restored value=$dg_value"
    rm -f "$GUARD_ORIG"
}

log(){ echo "$*" >&2; }
case "$1" in
    stock) [ ! -e "$GUARD_ORIG" ] && drive_preflight && drive_read || exit 10;;
    video) drive_guard || exit 11
        timeout 2 odindb-send -s camera -p forward_input_events | grep -qx 'forward_input_events = E_CameraKeyOption_Override(3)' || exit 12;;
    *) exit 2;;
esac
echo "policy=$dg_flags drive=$dg_value"
timeout 3 odindb-send -s camera -p drive_mode,enabled_drive_modes,forward_input_events,focus_mode,enabled_focus_modes,focus_area,object_detection,af_status,eshutter_current,do_exposure_active,stream_group,live_view_state
