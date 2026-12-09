# Only runs in the owned ISP video session before the UI sees up.
wait_colour_progress() {
    vc_base=$1; vc_stop=$(( $(uptime_s) + $2 ))
    while :; do
        cancel_enter && return 1
        vc_now=$(status_field preview_seen)
        case "$vc_now" in ""|*[!0-9]*) ;; *) [ "$vc_now" -gt "$vc_base" ] && [ "$vc_now" -ge 3 ] && return 0;; esac
        [ "$(uptime_s)" -lt "$vc_stop" ] || return 1
        sleep .15
    done
}
ensure_owned_isp_preview() {
    [ "$VIEW" = isp ] || return 0
    vc_source=$1
    [ -n "$vc_source" ] && [ "$(owned_pid)" = "$vc_source" ] || return 1
    vc_first=$(status_field preview_seen); vc_raw=$(status_field raw_total)
    case "$vc_first:$vc_raw" in *[!0-9:]*|:*|*:) return 1;; esac
    [ "$vc_raw" -gt 0 ] || return 1
    if wait_colour_progress "$vc_first" 1; then
        [ "$(owned_pid)" = "$vc_source" ] || return 1
        log "isp_preview_ready source=$vc_source"
        return 0
    fi
    # Startup on this graph can have a live RAW source but no color. In this
    # case only, start the existing on-demand LiveviewML child once. Do not
    # stop/restart a child that may already own displayed frames.
    [ "$(status_field preview_seen)" = 0 ] && [ "$TRIAL_VOT" = 1 ] &&
        [ -f "$LIVE/vot-session-up" ] && [ "$(owned_pid)" = "$vc_source" ] || return 1
    cancel_enter && return 1
    vc_reply=$(timeout 5 odindb-send -s camera -m start_dcam_stream 2 2>&1) || {
        log "isp_preview_ml_start_rejected $(printf "%s" "$vc_reply" | tr "\n" " " | cut -c1-96)"
        return 1
    }
    # An RPC acknowledgement alone is not readiness: require actual frames.
    wait_colour_progress 0 4 && [ "$(owned_pid)" = "$vc_source" ] || return 1
    log "isp_preview_ml_started source=$vc_source colour=$(status_field preview_seen)"
}
