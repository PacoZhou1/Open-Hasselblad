# Isolated asynchronous job. The main loop still owns mode/temperature/USB.
prr_short_job() {
    trap - 0
    LOG=$ROOT/video/session.log
    if [ "$1" = stop ]; then
        IFS= read -r prev < "$LIVE/status.json" || exec sh "$SESSION" stop
        case "$prev" in
          *'"state":"recording"'*'"codec":"prores_raw"'*) ;;
          *) exec sh "$SESSION" stop;;
        esac
        part=${prev#*\"clip\":\"}; c=${part%%\"*}
        case "$c" in "$CLIPS"/.x2v-staging/X2V_PRR_*) ;; *) exec sh "$SESSION" stop;; esac
        case "${c#"$CLIPS/.x2v-staging/"}" in *[!A-Za-z0-9_]*) exec sh "$SESSION" stop;; esac
        log stop_route
        post_stop || return 5
        read -r up rest < /proc/uptime
        stop_deadline=$((${up%%.*}+40))
        while :; do
            if IFS= read -r prev < "$LIVE/status.json"; then
                case "$prev" in
                    *'"seq_ack":'"$n"','*'"last_clip":"'"$c"'",'*) break;;
                esac
            fi
            read -r up rest < /proc/uptime
            [ "$stop_deadline" -gt "${up%%.*}" ] || { log "finalize_timeout $c"; return 6; }
            sleep 0.08
        done
        log stop_commit
        . /system/etc/x2v/x2v_motion_storage_20261117a.sh || return 6
        x2v_publish_prr "$c"
        return $?
    fi
    [ "$1" = rec ] && [ "$2" = prores_raw ] || return 3
    log record_guard_begin
    prr_live() {
        [ ! -e "$LIVE/drive-lost" ] && [ ! -e "$RUN/shutdown-requested" ] &&
        read -r current < "$LIVE/session" && [ "$current" = up ] &&
        read -r owner < "$LIVE/service.pid" && [ "$owner" = "$START_SOURCE" ] &&
        read -r rate < "$LIVE/fps" && [ "$rate" = "$FPS" ] &&
        read -r before < "$LIVE/seq" && [ "$before" = "$START_SEQ" ]
    }
    valid_pid "$START_SOURCE" && prr_live && rec_route || {
        log rec_refused_unprotected_keys; return 3
    }
    log record_guard_pass
    . /system/etc/x2v/x2v_motion_storage_20261117a.sh || return 4
    d=$(x2v_new_prr_dir) || return 4
    log record_slot_ready
    if ! prr_live || ! usb_mounted_rw; then
        # The helper returns a fresh empty directory on the camera disk.
        # Leave it untouched if ownership of that disk is in doubt.
        log rec_refused_session_changed
        return 3
    fi
    codec=prores_raw
    send_record || return 5
    printf '%s\n' "$d"
}
