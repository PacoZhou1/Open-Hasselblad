# Fractional boot clock: crossing a second is never proof of a full wait.
s9_clock() {
    read s9_ts s9_ignore < /proc/uptime || return 1
    case "$s9_ts" in *[!0-9.]*|*.*.*) return 1;; *.[0-9][0-9]) ;; *) return 1;; esac
    s9_ticks=${s9_ts%.*}${s9_ts#*.}
    while [ "${s9_ticks#0}" != "$s9_ticks" ];do s9_ticks=${s9_ticks#0}; done
    s9_ticks=${s9_ticks:-0}
}
s9_progress() {
    s9_clock || return 1
    ep_limit=$((s9_ticks+100*$2))
    while :;do
        cancel_enter && return 1
        if s9_status;then
            if [ "$ep_pv" -gt "$1" ] && [ "$ep_pv" -ge 3 ] && [ "$ep_raw" -gt "$ep_from" ];then
                entry_owner "$ep_service";return $?
            fi
            # Return a distinct result only for confirmed raw-only progress.
            if [ "$1" = 0 ] && [ "$2" = 1 ] &&
               [ "$ep_pv" = 0 ] && [ "$ep_raw" -ge $((ep_from+6)) ] &&
               [ "$ep_raw" -ge 18 ];then return 2;fi
        fi
        s9_clock && [ "$s9_ticks" -lt "$ep_limit" ] || return 1
        sleep .065
    done
}
