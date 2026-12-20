# Only the cold-start preference uses this path. A normal Drive Mode tap
# is not a boot and must neither be retried here nor fight a cancellation.
# Store the operating mode separately from the video preference until every
# prerequisite can be observed; no video job owns the camera at this point.
boot_note() {
    if [ "$1" != "$BOOT_REASON" ]; then
        BOOT_REASON=$1
        log "startup state=$1 target=$DESIRED phase=$S_SES rate=$FPS"
    fi
}
boot_finish() {
    BOOT_PENDING=0
    boot_note "$1"
}
boot_abandon() {
    boot_finish "$1"
    # No source has been created. Release the cold request, without writing
    # through a storage export or taking over a native prompt.
    set_desired photo
    PROMPT_WAIT=0
    ENTER_FAILS=0
    ENTER_AT=0
}
boot_prepare() {
    BOOT_PENDING=0 BOOT_REASON=none BOOT_SINCE=0 BOOT_ENTRY=0 BOOT_REPAIR=0
    BOOT_NEXT=0 BOOT_FAILURE=0 BOOT_OLD_BEAT=none
    if [ -f "$GUARD_ORIG" ] && [ "$S_SES" = down ]; then BOOT_REPAIR=1; fi
    if [ "$DESIRED" = video ] && [ "$S_SES" = down ]; then
        now; BOOT_SINCE=$NOW
        BOOT_PENDING=1
        boot_note waiting
    fi
}
# On normal video shutdown the stock service may persist SlowBurst. It is
# safe to consume the old journal only while the stock service owns the graph.
# A different selection always wins, as in drive_restore().
boot_stock_owner() {
    [ "$S_SES" = down ] && [ -z "$JOB" ] && [ "$SHUTDOWN" = 0 ] &&
    [ "$USB_PACKET_FRESH:$USB_NATIVE_HOLD:$USB_PROCESSING" = 1:0:0 ] &&
    [ ! -f "$LIVE/service.pid" ] && [ ! -f "$RUN/shutdown-requested" ] &&
    [ "$(getprop init.svc.camera-service)" = running ] || return 1
    cold_owner=$(pidof camera-service) || return 1
    valid_pid "$cold_owner" && [ "/proc/$cold_owner/exe" -ef /system/bin/camera-service ] || return 1
    cold_busy=$(timeout 2 odindb-send -s camera -p do_exposure_active 2>/dev/null) || return 1
    [ "$cold_busy" = 'do_exposure_active = false' ] &&
        [ "$(pidof camera-service)" = "$cold_owner" ] &&
        [ ! -e "$RUN/shutdown-requested" ]
}
boot_drive_step() {
    [ "$BOOT_REPAIR" = 1 ] || return 0
    [ -e "$GUARD_ORIG" ] || { BOOT_REPAIR=0; return 0; }
    [ "$RESUME_POWER" = active ] && [ "$USB_PACKET_FRESH:$USB_NATIVE_HOLD:$USB_PROCESSING" = 1:0:0 ] || return 1
    now; [ "$NOW" -ge "$BOOT_NEXT" ] || return 1
    BOOT_NEXT=$((NOW+2))
    boot_stock_owner && drive_restore && [ ! -e "$GUARD_ORIG" ] || return 1
    BOOT_REPAIR=0
    BOOT_NEXT=0
    # Re-sample USB after changing the drive; never dispatch on stale data.
    BOOT_OLD_BEAT=$USB_HEARTBEAT
    WAKE_USB_T=-10
    log "startup drive_recovered"
}
# Called while the stock owner still has the camera. No sensor operations.
boot_wait() {
    [ "$BOOT_PENDING" = 1 ] || return 1
    if [ "$DESIRED" != video ] || [ "$S_SES" = up ]; then
        boot_finish cancelled
        return 1
    fi
    now
    if [ $((NOW-BOOT_SINCE)) -ge 15 ]; then
        log "startup_timeout reason=$BOOT_REASON"
        boot_abandon timeout
        return 0
    fi
    if [ "$USB_PACKET_FRESH" != 1 ] || [ "$BOOT_OLD_BEAT" = "$USB_HEARTBEAT" ]; then
        boot_note checking
    elif [ "$USB_LEND_HOLD" = 1 ] || [ "$USB_EXPORT" = 1 ] || [ "$USB_PTP" = 1 ]; then
        boot_abandon storage
    elif [ "$USB_NATIVE_HOLD" = 1 ]; then
        boot_note prompt
    elif [ "$USB_PROCESSING" != 0 ] || ! usb_mounted_rw; then
        boot_note storage_busy
    elif [ "$RESUME_POWER" != active ] || [ $((NOW-RESUME_POWER_AT)) -gt 5 ];then
        boot_note power
    elif [ "$TEMP_STATUS" = high ] || [ "$TEMP_STATUS" = critical ]; then
        boot_abandon temperature
    elif [ "$GUI_OK" != 1 ]; then
        boot_note controls
    elif [ -f "$GUARD_ORIG" ]; then
        boot_note drive
    else
        BOOT_ENTRY=1
        boot_finish dispatch
        return 1
    fi
    return 0
}
