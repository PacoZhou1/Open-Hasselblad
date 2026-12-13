# The camera controller can start a still before the forwarded key arrives.
# The OEM delayed drive disallows FastCapture. With Override the key still
# goes to the existing native shutter counter. Never start a timer here.
GUARD_ORIG=/blackbox/x2v-native-20261011/video/drive-before-video
drive_read() {
    dg_line=$(timeout 2 odindb-send -s camera -p drive_mode 2>/dev/null) || return 1
    case "$dg_line" in
        "drive_mode = E_DriveModes_"*"("[0-7]")") ;;
        *) return 1;;
    esac
    dg_value=${dg_line%?}; dg_value=${dg_value##*[!0-9]}
    [ "$dg_value" != 2 ] || [ "$dg_line" = 'drive_mode = E_DriveModes_SelfTimer(2)' ]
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
drive_guard() {
    drive_read || return 1
    [ "$dg_value" = 2 ] && return 0
    # Before the first mutation, retain the user's actual selection across
    # process death and power cycling, outside /tmp. Do not save the guard.
    printf '%s\n' "$dg_value" > "$GUARD_ORIG.new" &&
        mv -f "$GUARD_ORIG.new" "$GUARD_ORIG" || return 1
    log "drive_guard original=$dg_value"
    drive_write 2
}
drive_restore() {
    [ -f "$GUARD_ORIG" ] || return 0
    IFS= read -r dg_orig < "$GUARD_ORIG" || return 1
    case "$dg_orig" in 0|1|3|4|5|6|7) ;; *) return 1;; esac
    drive_read || return 1
    # A new explicit choice from the native drive grid takes precedence.
    if [ "$dg_value" = 2 ]; then drive_write "$dg_orig" || return 1; fi
    log "drive_restored value=$dg_value"
    rm -f "$GUARD_ORIG"
}
