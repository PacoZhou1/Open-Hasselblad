    quick_route() {
        # A positive, current, three-field answer is mandatory. Retry only
        # transport failure, never an explicit negative or malformed answer.
        guard_attempt=1
        while [ "$guard_attempt" -le 2 ];do
            prr_live || return 1
            if reply=$(timeout 2 /system/bin/x2v_s9state_f09b20cb keys 2>/dev/null);then
                case "$reply" in *[!0-9\ ]*|'') log route_incomplete; return 1;; esac
                set -- $reply
                if [ "$#" = 3 ] && [ "$2:$3" = 6:3 ] && drive_flags_valid "debug_options = $1";then
                    [ "$guard_attempt" = 1 ] || log route_confirmed_after_retry
                    return 0
                fi
                log "route_rejected value=$reply"
                return 1
            else
                log "route_read_missed try=$guard_attempt rc=$?"
            fi
            guard_attempt=$((guard_attempt+1))
        done
        prr_live && drive_policy && rec_route || return 1
        log route_confirmed_native
    }
