# The stock camera owns a manual request until the first enter job. Do not
# borrow the cold-boot deadline or consent to stale USB data from photo idle.
MODE_COMMAND_ID= MANUAL_SINCE=-1 MANUAL_REASON=none MANUAL_BEAT= ENTER_SINCE=-1
manual_begin() {
    MODE_COMMAND_ID=$CMD_ID
    if [ "$S_SES" = down ] && [ -z "$JOB" ] && [ "$BOOT_PENDING" = 0 ];then
        now
        MANUAL_SINCE=$NOW MANUAL_REASON=none MANUAL_BEAT=$USB_HEARTBEAT
    fi
}
manual_note() {
    [ "$MANUAL_REASON" != "$1" ] || return 0
    MANUAL_REASON=$1
    log "manual_wait reason=$1 ticket=$MODE_COMMAND_ID"
}
manual_wait() {
    [ "$MANUAL_SINCE" -ge 0 ] || return 1
    if [ "$DESIRED" != video ] || [ "$S_SES" != down ] || [ "$BOOT_PENDING" != 0 ];then
        MANUAL_SINCE=-1;return 1
    fi
    now
    if [ "$USB_PACKET_FRESH" != 1 ] || [ "$MANUAL_BEAT" = "$USB_HEARTBEAT" ];then manual_note checking
    elif [ "$USB_LEND_HOLD" = 1 ] || [ "$USB_EXPORT" = 1 ] || [ "$USB_PTP" = 1 ];then manual_note storage
    elif [ "$USB_NATIVE_HOLD" = 1 ] || [ "$USB_PROMPT" = 1 ];then manual_note prompt
    elif [ "$USB_PROCESSING" != 0 ];then manual_note processing
    elif [ "$BOOT_PREF" != done ];then manual_note preferences
    elif [ "$BOOT_REPAIR" = 1 ] || [ -e "$GUARD_ORIG" ];then
        BOOT_REPAIR=1; manual_note drive
    elif [ "$GUI_OK" != 1 ];then manual_note controls
    elif [ "$TEMP_STATUS" = high ] || [ "$TEMP_STATUS" = critical ];then manual_note temperature
    elif [ "$RESUME_POWER" != active ] || [ $((NOW-RESUME_POWER_AT)) -gt 5 ];then manual_note power
    elif ! usb_mounted_rw;then manual_note mount
    else
        manual_note dispatch
        MANUAL_SINCE=-1
        return 1
    fi
    if [ $((NOW-MANUAL_SINCE)) -ge 12 ];then
        log "manual_abandon reason=$MANUAL_REASON"
        set_desired photo
        MANUAL_SINCE=-1 PROMPT_WAIT=0 ENTER_FAILS=0 ENTER_AT=0
        case "$MANUAL_REASON" in
            prompt) DETAIL="请处理机身提示，再进入视频";;
            storage|mount|processing) DETAIL="存储尚未就绪，请稍后重试";;
            temperature) DETAIL="机身温度过高，暂不能进入视频";;
            preferences|drive) DETAIL="拍照设置尚未恢复，请稍后重试";;
            *) DETAIL="相机尚未就绪，已取消切换";;
        esac
        if [ "$PHOTO_BOOT_READY" != 1 ] && [ ! -f "$LIVE/photo-ready" ];then BOOT_FAILURE=1;fi
    fi
    return 0
}
# In-flight cancellation goes through the existing enter worker and its
# photo restoration. No forced kills, unlocking a shutter or early UI release.
entry_expire() {
    [ "$JOB_KIND" = enter ] && [ "$ENTER_SINCE" -ge 0 ] && [ "$S_SES" = down ] &&
        [ "$DESIRED" = video ] && [ "$SHUTDOWN" = 0 ] || return 0
    now
    if [ $((NOW-ENTER_SINCE)) -ge 38 ];then
        log "enter_expired ticket=$MODE_COMMAND_ID"
        set_desired photo
        ENTER_SINCE=-1
    fi
}
