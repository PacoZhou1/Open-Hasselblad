    valid_pid "$START_SOURCE" && prr_live && usb_mounted_rw || {
        log rec_refused_session_changed; return 3
    }
    . /system/etc/x2v/x2v_motion_storage_20261117a.sh || return 4
    # Each reader only observes one stock service. Both run in the job,
    # never on the event loop. Only this job may post to the camera.
    drive_policy & check_policy=$!
    rec_route & check_route=$!
    d=$(x2v_new_prr_dir) || d=""
    log record_slot_ready
    guard_failed=0
    wait "$check_policy" || guard_failed=1
    wait "$check_route" || guard_failed=1
    if [ "$guard_failed" = 1 ] || ! prr_live || ! usb_mounted_rw; then
        # Never touch a different owner's media, or remove nonempty data.
        if [ -n "$d" ] && prr_live && usb_mounted_rw; then
            case "$d" in "$CLIPS"/.x2v-staging/X2V_PRR_*) rmdir "$d" 2>/dev/null || :;; esac
        fi
        log rec_refused_unprotected_keys
        return 3
    fi
    [ -n "$d" ] || return 4
    log record_guard_pass
