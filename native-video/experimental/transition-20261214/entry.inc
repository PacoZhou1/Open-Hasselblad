# Entry-only functions. No background controller, persistent service change,
# or additional camera commands in the recording or shutdown hot paths.
entry_owner() {
    IFS= read -r ep_pid 2>/dev/null < "$LIVE/service.pid" || return 1
    case "$ep_pid" in ''|0|1|*[!0-9]*) return 1;; esac
    [ "$ep_pid" = "$1" ] && [ "/proc/$ep_pid/exe" -ef "$SERVICE" ] || return 1
    ep_match=0
    while IFS= read -r -d '' ep_var; do
        if [ "$ep_var" = "LD_PRELOAD=$PRELOAD" ]; then ep_match=1;break;fi
    done 2>/dev/null < "/proc/$ep_pid/environ"
    [ "$ep_match" = 1 ] && [ "/proc/$ep_pid/exe" -ef "$SERVICE" ]
}
entry_now() { read ep_now ignored < /proc/uptime; ep_now=${ep_now%%.*}; }

# One read of busy flags and the graph the caller will act on next.
# Decode each key explicitly. Missing, duplicated, non-idle or unrecognised
# fields can never grant a transition.
entry_read() {
    ep_reply=$(timeout 3 odindb-send -s camera -p "$BUSY,$IDLE,exposures_processing_counter,$STATE" 2>/dev/null) || return 1
    ep_mask=0 ep_group= ep_live= ep_transport= ep_crop=
    while IFS=' ' read -r ep_key ep_eq ep_value;do
        [ "$ep_eq" = '=' ] || return 1
        case "$ep_key:$ep_value" in
            setup_dcam_stream_group_active:false) ep_bit=1;;
            start_dcam_stream_active:false) ep_bit=2;;
            stop_dcam_stream_active:false) ep_bit=4;;
            teardown_current_dcam_stream_group_active:false) ep_bit=8;;
            set_live_view_active:false) ep_bit=16;;
            do_exposure_active:false) ep_bit=32;;
            do_exposure_extended_active:false) ep_bit=64;;
            do_exposure_extended2_active:false) ep_bit=128;;
            find_focus_active:false) ep_bit=256;;
            zoom_active:false) ep_bit=512;;
            exposures_processing_counter:0) ep_bit=1024;;
            stream_group:E_StreamGroup_*) ep_bit=2048;ep_group=$ep_value;;
            live_view_state:E_LiveViewState_*) ep_bit=4096;ep_live=$ep_value;;
            liveview_transport_mode_current:E_LiveviewTransportMode_*) ep_bit=8192;ep_transport=$ep_value;;
            crop_mode_current:E_CropMode_*) ep_bit=16384;ep_crop=$ep_value;;
            *) return 1;;
        esac
        [ $((ep_mask & ep_bit)) = 0 ] || return 1
        ep_mask=$((ep_mask | ep_bit))
    done <<X2V_ENTRY
$ep_reply
X2V_ENTRY
    [ "$ep_mask" = 32767 ] && [ "/proc/$ep_service/exe" -ef "$SERVICE" ]
}

entry_idle() {
    entry_now; ep_deadline=$((ep_now + ${2:-20}))
    ep_attempt=0
    while :;do
        cancel_enter_now
        ep_attempt=$((ep_attempt+1))
        if entry_read;then
            case "$1" in
                any) return 0;;
                normal)
                    if [ "$ep_crop" = 'E_CropMode_None(0)' ] &&
                       [ "$ep_transport" = 'E_LiveviewTransportMode_None(0)' ]; then
                        case "$ep_group" in 'E_StreamGroup_Still16bit(0)'|'E_StreamGroup_Max(255)') return 0;; esac
                    fi;;
                still) [ "$ep_group" != 'E_StreamGroup_Still16bit(0)' ] || return 0;;
                off) [ "$ep_group" != 'E_StreamGroup_Max(255)' ] || return 0;;
                video) [ "$ep_group" != 'E_StreamGroup_LiveviewRawCalib(13)' ] || return 0;;
                *) return 1;;
            esac
        fi
        entry_now
        if [ "$ep_now" -ge "$ep_deadline" ] || [ ! -d "/proc/$ep_service" ];then
            log "entry_wait_failed $1 attempts=$ep_attempt group=${ep_group:-unknown}"
            return 1
        fi
        sleep .1
    done
}
entry_verify() {
    # Only files from the otherwise immutable per-rate manifest. One
    # sha256sum invocation instead of eleven shell pipelines.
    sha256sum -c - >/dev/null 2>&1 <<X2V_MANIFEST
$SP_SHA  $SP
$CONF_SHA  $CONF
$LIB_SHA  $LIB
$OBSERVER_SHA  $OBSERVER
$GUARD_SHA  $GUARD
c11ac5ee82086aa26b572078dedc603b4e753c10918f6c65e55444f8d167570d  $PREF_HELPER
2ae7cc3c2f7d152b72ffe0cafcf21df968e7e95b6939f39f7bf90c0e3abab910  $PREF_DAEMON
62901af6a1e4e77a4b77f9d66f3f3597b7381517f1fd56502b5e47eea426f6a8  $PREF_ATOMIC
$ENTRY_SHA  $ENTRY
$AF_INTENT_SHA  $AF_INTENT_HELPER
X2V_MANIFEST
}
# Called after the original focus helper is sourced. Merge the common
# idle snapshot; preserve its full stop-and-wait path for active AF.
entry_intent_read() {
    ep_fields=touch_tracking,arbitrary_tracking,focus_point
    ep_need=7
    if [ "$1" = initial ];then
        ep_fields=$ep_fields,af_status,find_focus_active,find_focus_extended_active,start_session_active,stop_session_active
        ep_need=255
    fi
    entry_owner "$af_intent_pid" && ! cancel_enter || return 1
    ep_af=$(timeout 2 odindb-send -s camera -p "$ep_fields" 2>/dev/null) || return 1
    ep_seen=0
    while IFS=' ' read -r ep_name ep_eq ep_val;do
        [ "$ep_eq" = '=' ] || return 1
        case "$ep_name:$ep_val" in
            touch_tracking:true|touch_tracking:false) ep_tag=1;ep_touch=$ep_val;;
            arbitrary_tracking:true|arbitrary_tracking:false) ep_tag=2;ep_arbitrary=$ep_val;;
            focus_point:*) ep_tag=4;ep_point=$ep_val;;
            'af_status:E_AutoFocusStatus_Idle(1)') ep_tag=8;;
            find_focus_active:false) ep_tag=16;;
            find_focus_extended_active:false) ep_tag=32;;
            start_session_active:false) ep_tag=64;;
            stop_session_active:false) ep_tag=128;;
            *) return 1;;
        esac
        [ $((ep_seen & ep_tag)) -eq 0 ] || return 1
        ep_seen=$((ep_seen | ep_tag))
    done <<X2V_INTENT
$ep_af
X2V_INTENT
    [ "$ep_seen" -eq "$ep_need" ] && af_intent_decimal "$ep_point" &&
        entry_owner "$af_intent_pid" && ! cancel_enter
}
entry_clear_intent() {
    af_intent_pid=$1
    if ! entry_intent_read initial; then
        # No writes yet: malformed, unsettled, or active AF follows the
        # existing cancellation, retry and native stop-confirmation path.
        log s9_intent_full
        af_intent_clear_at_entry "$1"
        return $?
    fi
    log s9_af_idle
    pref_commit_request arm false || return 1
    entry_owner "$af_intent_pid" && ! cancel_enter || return 1
    log s9_af_ledger
    [ "$ep_touch" = false ] || af_intent_set touch_tracking false || return 1
    ep_clean=$((ep_point & 1073741823))
    [ "$ep_point" = "$ep_clean" ] || af_intent_set focus_point "$ep_clean" || return 1
    [ "$ep_arbitrary" = false ] || af_intent_set arbitrary_tracking false || return 1
    ep_check=0
    while [ "$ep_check" -lt 10 ];do
        entry_owner "$af_intent_pid" && ! cancel_enter || return 1
        if entry_intent_read final && [ "$ep_touch:$ep_arbitrary" = false:false ] &&
           [ "$ep_point" = "$ep_clean" ];then
            log af_intent_entry_cleared
            return 0
        fi
        ep_check=$((ep_check+1)); sleep .1
    done
    log af_intent_clear_unconfirmed
    return 1
}
entry_stop_stock() {
    ep_service=$(pidof camera-service)
    case "$ep_service" in ''|0|1|*[!0-9]*) return 1;; esac
    entry_idle any || return 1
    if [ "$ep_live" = 'E_LiveViewState_Active(1)' ];then
        live_view false && entry_idle any || return 1
    fi
    if [ "$ep_group" = 'E_StreamGroup_Still16bit(0)' ];then
        op teardown_current_dcam_stream_group && entry_idle any || return 1
    fi
    [ "/proc/$ep_service/exe" -ef "$SERVICE" ] && ! cancel_enter
}
