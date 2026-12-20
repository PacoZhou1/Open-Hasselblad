# Photo framing persists across camera-service replacement. Exact enum
# pairs only; never pass the contents of a journal to the setter.
CROP_GUARD=/blackbox/x2v-native-20261011/video/crop-before-video
crop_decode() {
    case "$1" in
        'E_CropMode_None(0)') crop_value=0;;
        'E_CropMode_Ratio65to24(1)') crop_value=1;;
        'E_CropMode_Ratio1to1(2)') crop_value=2;;
        *) return 1;;
    esac
}
crop_read() {
    crop_raw=$(timeout 2 odindb-send -s camera -p crop_mode_current 2>/dev/null) || return 1
    case "$crop_raw" in 'crop_mode_current = '*) crop_decode "${crop_raw#crop_mode_current = }";; *) return 1;; esac
}
crop_write() {
    timeout 3 odindb-send -s camera -p crop_mode_current -- "$1" >/dev/null 2>&1 || return 1
    crop_try=0
    while [ "$crop_try" -lt 6 ];do
        crop_read && [ "$crop_value" = "$1" ] && return 0
        crop_try=$((crop_try+1))
        sleep .1
    done
    return 1
}
crop_restore() {
    [ -f "$CROP_GUARD" ] || return 0
    IFS= read -r crop_old < "$CROP_GUARD" || return 1
    case "$crop_old" in photo:1) crop_target=1;; photo:2) crop_target=2;; *) return 1;; esac
    [ "$(getprop init.svc.camera-service)" = running ] || return 1
    crop_read || return 1
    # An intervening user choice is authoritative.
    if [ "$crop_value" = 0 ];then crop_write "$crop_target" || return 1;fi
    log "crop_restored value=$crop_value"
    rm -f "$CROP_GUARD"
}
