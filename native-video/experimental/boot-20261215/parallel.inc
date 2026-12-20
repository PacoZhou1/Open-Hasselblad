# The video preference journal is independent of showing the two menu
# entries. Wait on the normal typed native health sample, not a second
# Qt client. Reuse the product's single-child accounting and owner checks.
boot_pref_init() {
    BOOT_PREF=done BOOT_PREF_JOB= BOOT_PREF_TRIES=0 BOOT_PREF_AT=0
    if [ "$S_SES" = down ] && [ -e "$ROOT/video/vot-arbitrary-preference" ];then
        BOOT_PREF=waiting
    fi
}
boot_pref_step() {
    case "$BOOT_PREF" in
        done) return 0;;
        running)
            reap_bg $BOOT_PREF_JOB || return 0
            BOOT_PREF_JOB=
            if [ "$BG_RC" = 0 ] && [ ! -e "$ROOT/video/vot-arbitrary-preference" ];then
                BOOT_PREF=done
                log boot_preference_restored
                return 0
            fi
            now; BOOT_PREF_AT=$((NOW+2)); BOOT_PREF=waiting
            log "boot_preference_retry rc=$BG_RC"
            if [ "$BOOT_PREF_TRIES" -ge 2 ];then BOOT_PREF=failed;fi
            return 0;;
        failed) return 0;;
    esac
    now
    [ "$RESUME_POWER" = active ] && [ $((NOW-RESUME_POWER_AT)) -le 5 ] &&
        [ "$NOW" -ge "$BOOT_PREF_AT" ] && [ "$SHUTDOWN" = 0 ] &&
        [ "$S_SES" = down ] && [ -z "$JOB" ] && [ ! -f "$LIVE/service.pid" ] &&
        [ ! -f "$RUN/shutdown-requested" ] &&
        [ "$USB_PACKET_FRESH:$USB_LEND_HOLD:$USB_PROCESSING" = 1:0:0 ] &&
        [ "$USB_EXPORT:$USB_PTP" = 0:0 ] || return 0
    BOOT_PREF_TRIES=$((BOOT_PREF_TRIES+1))
    bg timeout 12 sh /system/etc/x2v/x2v_vot_preference_20261113b.sh recover
    BOOT_PREF_JOB="$BG_PID $BG_PS"
    BOOT_PREF=running
    log boot_preference_start
}
