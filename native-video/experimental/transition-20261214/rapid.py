"""Only change the fast entry path. Preserve all stock controls and exit."""
from patch import one,HERE,patch

def session(s):
    s=patch(s)
    start=s.index('enter() {\n    ENTERING=1')
    end=s.index('# First exposure is not a frame receipt.',start)
    before,core,after=s[:start],s[start:end],s[end:]
    core=one(core,'    wait_no_error 30 || log "error_pending err=$(err)"',
      '''    [ "$ep_error" = none ] || wait_no_error 30 || { log error_pending; echo down > "$LIVE/session";return 8; }''')
    for label in ('stock_stopped','owned_ready'):
        phrase=next(k for k in core.splitlines() if k.startswith('    log "'+label+' err='))
        core=one(core,phrase,'    log '+label)
    core=one(core,'    if arm_video_keys;','    if s9_arm initial;')
    core=one(core,'    if ! arm_video_keys;','    if ! s9_arm final;')
    core=one(core,'    send prep 15 && [ "$(status_field encoder_ready)" = 1 ] || log prep_deferred',
             '''    s9_prepare || { log s9_prep_failed;cancel_restore;return 6; }''')
    core=one(core,'&& wait_idle 10 ||\n        log "live_view_shown_failed','&& entry_idle any 10 ||\n        log "live_view_shown_failed')
    core=one(core,'    if ! ensure_owned_isp_preview "$p";','    if ! s9_preview;')
    return before+(HERE/'rapid.inc').read_text()+'\n'+core+after

def supervisor(s):
    # Launch one fresh USB observation as soon as the request is accepted;
    # converge() still needs an affirmative, fresh and unclaimed packet.
    s=one(s,'video_on) set_desired video; DETAIL=""; ENTER_FAILS=0; ENTER_AT=0;;',
          '''video_on) set_desired video; DETAIL=""; ENTER_FAILS=0; ENTER_AT=0
            if [ "$S_SES" = down ] && [ -z "$JOB" ];then
                WAKE_USB_T=-10; wake_usb_sample
            fi;;''')
    s=one(s,'    if [ "$phase" = starting ];then sleep 0.06;else sleep 0.2;fi',
          '''    if [ "$phase" = starting ] || { [ "$DESIRED" = video ] &&
         [ "$S_SES" = down ] && [ -z "$JOB" ] && [ "$USB_NATIVE_HOLD" = 0 ]; };then
        sleep 0.06
    else sleep 0.2;fi''')
    # A whole process pipeline on every single tick was competing with
    # setup and presentation. Album browsing also allows read-only media.
    return one(s,"catalog_storage_ready() { [ -d \"$CLIPS\" ] && grep -q ' /mnt/media_rw/ssd ' /proc/mounts; }",
        '''catalog_storage_ready() {
    [ -d "$CLIPS" ] || return 1
    while read -r c_dev c_path c_other;do
        [ "$c_path" != /mnt/media_rw/ssd ] || return 0
    done </proc/mounts
    return 1
}''')
