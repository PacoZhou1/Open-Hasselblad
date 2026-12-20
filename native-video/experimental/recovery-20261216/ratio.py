"""Borrow only the framing setting for full-height readout; restore with original owner."""
from switch import HERE,one
def shared(s):
    return one(s,'\ndrive_read() {','\n'+(HERE/'crop.inc').read_text()+'\ndrive_read() {')
def session(s):
    s=shared(s)
    # wait_normal is a PHOTO-only check in this version.
    assert s.count("wait_normal ")==1
    s=one(s,"grep -qx 'crop_mode_current = E_CropMode_None(0)'",
          r"grep -Eqx 'crop_mode_current = E_CropMode_(None\(0\)|Ratio65to24\(1\)|Ratio1to1\(2\))'")
    s=one(s,'            drive_restore || log drive_restore_pending','''            drive_restore || log drive_restore_pending
            crop_restore || log crop_restore_pending''')
    s=one(s,'                normal)\n                    if [ "$ep_crop"',r'''                normal)
                    if [ "$ep_crop" != 'E_CropMode_None(0)' ] &&
                       [ "$ep_transport" = 'E_LiveviewTransportMode_None(0)' ];then
                        case "$ep_group" in
                        'E_StreamGroup_Still16bit(0)'|'E_StreamGroup_Max(255)')
                            if ! crop_decode "$ep_crop" || [ -e "$CROP_GUARD" ] ||
                               ! entry_owner "$ep_service" || cancel_enter;then
                                log "crop_not_owned value=$ep_crop";return 1
                            fi
                            crop_saved=$crop_value
                            crop_read && [ "$crop_value" = "$crop_saved" ] || return 1
                            printf 'photo:%s\n' "$crop_saved" >"$CROP_GUARD.tmp" &&
                                mv "$CROP_GUARD.tmp" "$CROP_GUARD" || return 1
                            entry_owner "$ep_service" && ! cancel_enter && crop_write 0 || return 1
                            log "crop_borrow original=$crop_saved"
                            # Only a subsequent complete normal snapshot can
                            # pass the unchanged full-frame entry gate.
                            continue;;
                        esac
                    fi
                    if [ "$ep_crop"''')
    return s
def supervisor(s):
    s=shared(s)
    s=one(s,'if [ -f "$GUARD_ORIG" ] && [ "$S_SES" = down ]; then BOOT_REPAIR=1; fi',
          'if { [ -f "$GUARD_ORIG" ] || [ -f "$CROP_GUARD" ]; } && [ "$S_SES" = down ]; then BOOT_REPAIR=1; fi')
    s=one(s,'    [ -e "$GUARD_ORIG" ] || { BOOT_REPAIR=0; return 0; }',
          '    [ -e "$GUARD_ORIG" ] || [ -e "$CROP_GUARD" ] || { BOOT_REPAIR=0; return 0; }')
    s=one(s,'boot_stock_owner && drive_restore && [ ! -e "$GUARD_ORIG" ]',
          'boot_stock_owner && drive_restore && crop_restore && [ ! -e "$GUARD_ORIG" ] && [ ! -e "$CROP_GUARD" ]')
    s=one(s,'elif [ -f "$GUARD_ORIG" ]; then\n        boot_note drive',
          'elif [ "$BOOT_REPAIR" = 1 ] || [ -f "$GUARD_ORIG" ] || [ -f "$CROP_GUARD" ]; then\n        boot_note drive')
    s=one(s,'elif [ "$BOOT_REPAIR" = 1 ] || [ -e "$GUARD_ORIG" ];then',
          'elif [ "$BOOT_REPAIR" = 1 ] || [ -e "$GUARD_ORIG" ] || [ -e "$CROP_GUARD" ];then')
    s=one(s,'    if [ "$BOOT_REPAIR" = 1 ]; then boot_drive_step || :; fi',
          '''    if [ "$S_SES" = down ] && [ -z "$JOB" ] && [ -e "$CROP_GUARD" ];then BOOT_REPAIR=1;fi
    if [ "$BOOT_REPAIR" = 1 ]; then boot_drive_step || :; fi''')
    return s

def startup(s):
    # Retry ONLY the read-only precondition. There is still precisely one
    # release, and never a retry after any action on the original GUI.
    l=s.index('    [ ! -e "$RUN/shutdown-requested" ]',s.index('cold_yield() {'))
    r=s.index('    log "cold_gui_release pid=$old"',l)
    wait='''    now; owner_end=$((NOW+9))
    while :;do
        [ ! -e "$RUN/shutdown-requested" ] && [ ! -e "$PROD/disable" ] || return 1
        touch_mode=$(getprop persist.hbl.touchtest)
        case "$touch_mode" in 0|"") ;; *) log cold_diagnostic; return 1;;esac
        gui_state=$(getprop init.svc.camera-gui)
        service_state=$(getprop init.svc.camera-service)
        old=$(pidof camera-gui 2>/dev/null) || old=
        if [ "$gui_state:$service_state:$touch_mode" = running:running:0 ] &&
            valid_pid "$old" && [ "/proc/$old/exe" -ef "$GUI" ];then
            owner=$(cold_owner GetConnectionUnixProcessID) || owner=
            case "$owner" in
                *"uint32 $old")
                    if [ "$(pidof camera-gui)" = "$old" ] && [ ! -f "$RUN/shutdown-requested" ];then break;fi;;
                *"uint32 "*) log owner_mismatch;return 1;;
            esac
        fi
        now
        if [ "$NOW" -ge "$owner_end" ];then
            log "cold_owner_timeout gui=$gui_state service=$service_state touch=$touch_mode"
            return 1
        fi
        sleep .25
    done
'''
    return s[:l]+wait+s[r:]
