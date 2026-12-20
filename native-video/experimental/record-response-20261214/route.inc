    # The publisher may observe the recorder before job_done has reaped
    # the launcher. Only accept the *new* sequence and a non-empty clip.
    case "$frames" in ''|*[!0-9]*) frames=0;; esac
    if [ "$JOB_KIND" = rec ] && [ "$CODEC" = prores_raw ] &&
       [ "$phase" = starting ] && [ "$s" = up ] &&
       [ "$st" = recording ] && [ "$ready" = true ] && [ "$USB_NATIVE_HOLD" = 0 ]; then
        sf seq_ack; rx_ack=$SF
        sf clip; rx_dir=$SF
        sf error; rx_err=$SF
        sf codec; rx_codec=$SF
        case "$START_SEQ" in ''|*[!0-9]*|0?*|???????????*) START_SEQ=;; esac
        if [ -n "$START_SEQ" ] && [ "$rx_ack" = "$((START_SEQ+1))" ] && [ "$rx_err" = 0 ] &&
           [ "${source_pid:-0}" -gt 1 ] && [ "$DESIRED" = video ] &&
           [ "$rx_codec" = "$CODEC" ] && [ -n "$rx_dir" ] && [ "$source_pid" = "$START_SOURCE" ] &&
           [ "$frames" -gt 0 ]; then
            phase=recording
        fi
    fi
    if [ "$phase" = recording ] && [ "$frames" -gt 0 ] && [ "$FIRST_FRAME_LOGGED" = 0 ]; then
        FIRST_FRAME_LOGGED=1
        log "first_visible_commit pid=$source_pid frames=$frames elapsed=$secs"
    fi
