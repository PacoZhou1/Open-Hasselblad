# First exposure is not a frame receipt. Preserve both existing controls and
# the drive policy. The camera service already supports multi-field queries.
rec_route() {
    drive_policy || return 1
    rec_snapshot=$(timeout 2 odindb-send -s camera -p drive_mode,forward_input_events 2>/dev/null) || return 1
    rec_got_drive=0; rec_got_key=0
    while IFS= read -r rec_line; do
        case "$rec_line" in
            'drive_mode = E_DriveModes_SlowBurst(6)') rec_got_drive=$((rec_got_drive+1));;
            'forward_input_events = E_CameraKeyOption_Override(3)') rec_got_key=$((rec_got_key+1));;
            *) return 1;;
        esac
    done <<X2V_REC_ROUTE
$rec_snapshot
X2V_REC_ROUTE
    [ "$rec_got_drive" = 1 ] && [ "$rec_got_key" = 1 ] && [ ! -e "$LIVE/drive-lost" ]
}
# The recorder writes compact JSON via atomic rename. Only the dedicated rec
# request uses this receipt; do not change stop or shutdown ordering.
rec_ack() {
    [ -f "$LIVE/status.json" ] && IFS= read -r rx < "$LIVE/status.json" || return 1
    case "$rx" in
        '{"schema":1,"token":"'*) ;;
        *) return 1;;
    esac
    case "$rx" in
        *'"seq_ack":'"$s"',"'*) ;;
        *) return 1;;
    esac
    case "$rx" in
        *'"state":"recording","seq_ack":'"$s"',"clip":"'"$d"'","codec":"'"$codec"'",'*)
            case "$rx" in *'"error":0,'*|*'"error":0}') return 0;; esac;;
    esac
    return 2
}

# Same mailbox, same deadlines and positive acknowledgement, no separate
# cat/sed/uptime processes spawned while the encoder is starting.
send_record() {
    s=0
    if [ -f "$LIVE/seq" ]; then read -r s < "$LIVE/seq" || return 1; fi
    case "$s" in ""|*[!0-9]*) return 1;; esac
    s=$((s+1))
    [ "$s" -gt 0 ] && printf '%s\n' "$s" > "$LIVE/seq" || return 1
    printf '%s rec %s %s\n' "$s" "$d" "$codec" > "$LIVE/command.tmp" &&
        mv "$LIVE/command.tmp" "$LIVE/command" || return 1
    read up rest < /proc/uptime
    until_at=$((${up%%.*}+15))
    log "record_command seq=$s"
    while :; do
        if rec_ack; then
            log "record_ack seq=$s"
            return 0
        else
            ack_result=$?
            if [ "$ack_result" != 1 ]; then
                log "record_ack_rejected seq=$s"
                return 1
            fi
        fi
        read up rest < /proc/uptime
        [ "${up%%.*}" -lt "$until_at" ] || { log "record_timeout seq=$s"; return 1; }
        sleep 0.05
    done
}

# Read the same compact, atomically replaced receiver status as publish().
# Fall back to the former stop implementation for a foreign codec/session.
rx_field() {
    IFS= read -r line < "$LIVE/status.json" || return 1
    part=${line#*\"$1\":}
    [ "$part" != "$line" ] || return 1
    part=${part#\"}
    VALUE=${part%%[\",\}]*}
}
post_stop() {
    read -r n < "$LIVE/seq" || return 1
    case "$n" in ""|*[!0-9]*|0?*|???????????*) return 1;; esac
    n=$((n+1))
    [ "$n" -gt 0 ] && printf '%s\n' "$n" > "$LIVE/seq" || return 1
    printf '%s stop\n' "$n" > "$LIVE/command.tmp" &&
        mv "$LIVE/command.tmp" "$LIVE/command" || return 1
    log "stop_command seq=$n"
    read up rest < /proc/uptime
    until_at=$((${up%%.*}+40))
    until rx_field seq_ack && [ "$VALUE" = "$n" ]; do
        read up rest < /proc/uptime
        [ "${up%%.*}" -lt "$until_at" ] || { log "ack_timeout $n stop"; return 1; }
        sleep 0.1
    done
    log "stop_ack seq=$n"
}
