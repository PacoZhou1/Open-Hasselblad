#!/system/bin/sh
# Resident video session (camera domain). enter: owned camera-service + group13 +
# resident receiver. rec/stop: clip commands. exit: restore stock service and GUI.
PATH=/sbin:/system/sbin:/system/bin:/system/xbin
export PATH
export X2V_REFERENCE_IQ=/blackbox/x2v-native-20261011/iq/hb722_reference_20261110c.bin
set -u
LIVE=/tmp/x2v-live
HOME_DIR=/blackbox/x2v-native-20261011/video
PREF_LEDGER=$HOME_DIR/vot-arbitrary-preference
PREF_HELPER=/system/etc/x2v/x2v_vot_preference_20261113b.sh
PREF_DAEMON=/system/etc/x2v/x2v_vot_preference_daemon_20261113f.sh
PREF_ATOMIC=/system/bin/x2v_prefsync_20261113b
AF_INTENT_HELPER=/system/etc/x2v/x2v_af_intent_init_20261117f.sh
AF_INTENT_SHA=2729ee4d61410c95958ccf017d3cf9babfae6bf3dd8787c667c9a8e3e18e98bd
. "$PREF_HELPER" || exit 4
# X2V_LIB/X2V_LIB_SHA: development override only; the supervisor never sets them.
LIB=/system/lib64/libx2v_tools24_20261110f.so
LIB_SHA=1a266a8cac783749728213c637a10adccdac34cecb351c8c3b456d487132b037
ETC=${X2V_ETC:-/system/etc/x2v}
SP=$ETC/imx861bqr_hb722.sp
SP_SHA=594f651e83a6d916e9af64ac96c718038c511c3a419028690982b079a6e729e4
# ISP view: the colour stream goes to the display plane (wl-disp, six buffers: with three the
# plane's hold halved the stream to 12 fps), as the stock liveview does: the ISP's own picture at
# the sensor's rate, none of it drawn by this side. $HOME_DIR/raw_view keeps the viewfinder the
# resident renders from the RAW stream instead.
if [ -f "$HOME_DIR/raw_view" ]; then
    VIEW=raw
    CONF=$ETC/imx861bqr_hb722.conf
    CONF_SHA=5558a0fc6a5864c4711a3f0d0fba5b66d775822d6522b599724a9921d0fca3aa
else
    VIEW=isp
    CONF=$ETC/imx861bqr_hb722_view_20261014zg.conf
    CONF_SHA=31c0c21f207c9ac840edc7834767d8670a22832bf3e64b7fb16518a7374a4363
fi
FPS=${X2V_FPS:-24}
if [ "${1:-}" != enter ] && [ -f "$LIVE/fps" ]; then read FPS < "$LIVE/fps"; fi
ADAPTER=mode21-c-24fps; GRAPH=mode21-c24; RESIDENT=GROUP13_MODE21C24_PRR_RESIDENT_V1
case "$FPS" in
 24) ;;
 25)
    LIB=/system/lib64/libx2v_tools25_20261110g.so
    LIB_SHA=557cb6e4042e236d51492be782ba238435f9de73043f06bdbe081390790bd35e
    CONF=$ETC/x2v_af_25_20261016.conf
    CONF_SHA=85344666bee507ebeb8f59a6a6b616a209f3f44dbae318ae46ce734027a60fa6
    VIEW=isp
    ADAPTER=mode21-c-25fps; GRAPH=mode21-c25; RESIDENT=GROUP13_MODE21C25_PRR_AF_V1;;
 30)
    LIB=/system/lib64/libx2v_tools30_20261110f.so
    LIB_SHA=a06f07d3e21f6e89b44f1351ad155f2641de4aff38662361774c8ce4a74cfe62
    CONF=$ETC/x2v_af_30_20261016.conf
    CONF_SHA=b5b8e3c5c6a6ecf108f1199d950e57597d64560726ef21b917b505e8e9aec14c
    VIEW=isp
    ADAPTER=mode21-d-30fps; GRAPH=mode21-d30; RESIDENT=GROUP13_MODE21D30_PRR_AF_V1;;
 *) echo invalid_fps >&2; exit 2;;
esac

# Isolated VOT rate trial. Each rate retains its own recording objects/readout.
TRIAL_VOT=1
OBSERVER=/system/lib64/libx2v_vot_observer_20261117g.so
OBSERVER_SHA=f278df23f03175a1a72175dfda490b3c683c5ef8f293c409470f3405b1057665
GUARD=/system/lib64/libx2v_mfguard_meta_20261116c.so
GUARD_SHA=c4d064e4eab9097a74d360a6cccd45314fc2156cac2638415e456ee1631d3f04
case "$FPS" in
 24)
    LIB=/system/lib64/libx2v_quality24_20261212b.so
    LIB_SHA=8fa4cfce87ac1b4d6ccfac9053ffa2697d96e917da95909ba692285937260a23
    export X2V_OEM_DPC_PROFILE=MODE21_C24_V1
    SP=/blackbox/x2v-touch-tracking-20261113-aecache-c-trial/imx861bqr_hb722.sp
    SP_SHA=631afbb11aba2252a638b7411cca59646221e1e86501da5bcfabdbb638f78dd8
    CONF=/blackbox/x2v-touch-tracking-20261113-aecache-c-trial/imx861bqr_hb722.conf
    CONF_SHA=0e3afa43b9510ea10d05a528fc75f8cef47bb46b21199c41661de7682279709e
    ;;
 25)
    LIB=/system/lib64/libx2v_quality25_20261212b.so
    LIB_SHA=6ad5e5ccf0815d0b3d5c64d5fccabfa0915dd2bcabe5a3df0ee442d46e57cb15
    export X2V_OEM_DPC_PROFILE=MODE21_C25_V1
    SP=/blackbox/x2v-vot-rates-20261113g/25/imx861bqr_hb722.sp
    SP_SHA=631afbb11aba2252a638b7411cca59646221e1e86501da5bcfabdbb638f78dd8
    CONF=/blackbox/x2v-vot-rates-20261113g/25/imx861bqr_hb722.conf
    CONF_SHA=464ad230cf6e197e303a125656521e065bbfe40f3520e0d41e639530174e4434
    ;;
 30)
    LIB=/system/lib64/libx2v_quality30_20261212b.so
    LIB_SHA=bf2c0c36bcd64524e41cbcebd08230a99dc41773b44803a95a12e9c538aa21ab
    export X2V_OEM_DPC_PROFILE=MODE21_D30_V1
    SP=/blackbox/x2v-vot-rates-20261113g/30/imx861bqr_hb722.sp
    SP_SHA=631afbb11aba2252a638b7411cca59646221e1e86501da5bcfabdbb638f78dd8
    CONF=/blackbox/x2v-vot-rates-20261113g/30/imx861bqr_hb722.conf
    CONF_SHA=b6ccda058a0d8f31dfde9db3d6ae2c6610f766d17f677ace1f9c74b7cbfb5992
    ;;
 *) echo invalid_vot_fps >&2; exit 2;;
esac
VIEW=isp
PRELOAD=$OBSERVER:$LIB:$GUARD:/system/lib64/libx2v_motion_capture_20261117b.so
ENTRY=/system/lib64/libx2v_capture_entry_20261117g.so
ENTRY_SHA=0b729b79c65dba2acb5d7fa8401e88e952be1a623ee2887e13f0cdb44a6e117a
PRELOAD=$PRELOAD:$ENTRY
export X2V_CAPTURE_ENTRY_GUARD=OWNED_RAW_STILL_REJECT_20261117C
export X2V_MOTION_CAPTURE=NATIVE_MOTION_20261117
export X2V_MOTION_TRACE_DQ=1

SERVICE=/system/bin/camera-service
CLIPS=/mnt/media_rw/ssd/X2V_RAW
. /system/etc/x2v/x2v_motion_storage_20261117a.sh
# stop: stop camera-gui for the session; keep: leave it alone; overlay: a supervisor owns camera-gui.
GUI_MODE=overlay
LOG=$HOME_DIR/session.log
BUSY=setup_dcam_stream_group_active,start_dcam_stream_active,stop_dcam_stream_active,teardown_current_dcam_stream_group_active,set_live_view_active
G_NORMAL='E_StreamGroup_(Still16bit\(0\)|Max\(255\))'
G13='E_StreamGroup_LiveviewRawCalib(13)'


ENTERING=0; ENTER_CANCELLED=0
cancel_enter() {
    [ "$ENTERING" = 1 ] && [ "${X2V_PRODUCT_MANAGED:-0}" = 1 ] || return 1
    if [ -f /tmp/x2v-product/shutdown-requested ]; then
        ENTER_CANCELLED=1; log enter_cancel_shutdown; return 0
    fi
    wanted=
    [ ! -f /blackbox/x2v-native-20261011/product/mode ] || read wanted < /blackbox/x2v-native-20261011/product/mode
    [ "$wanted" = photo ] || return 1
    ENTER_CANCELLED=1
    log enter_cancel_requested
    return 0
}
cancel_restore() {
    if [ -f /tmp/x2v-product/shutdown-requested ]; then shutdown_fast
    else restore_stock; fi
}
cancel_enter_now() {
    if cancel_enter; then cancel_restore; exit 12; fi
}

uptime_s() { read up rest < /proc/uptime; printf '%s\n' "${up%%.*}"; }
log() { read up rest < /proc/uptime; printf '%s %s\n' "$up" "$*" >> "$LOG"; }
field() { timeout 3 odindb-send -s camera -p "$1" 2>/dev/null | sed -n "s/^$1 = //p"; }
# "none" or "<code>/<action>"; action 0 is Critical, which only a reboot clears.
err() {
    e=$(timeout 3 odindb-send -s error -p active_error,current_error 2>/dev/null)
    printf '%s\n' "$e" | grep -qx 'active_error = false' && { echo none; return; }
    printf '%s\n' "$e" | sed -n 's/^current_error = .*ACTION = \([0-9]*\).*CODE = \([0-9]*\).*/\2\/\1/p'
}
critical() { case "$(err)" in */0|'') return 0;; esac; return 1; }
wait_no_error() {
    wait_no_error_end=$(( $(uptime_s) + $1 ))
    while [ "$(err)" != none ]; do
        cancel_enter_now
        [ "$(uptime_s)" -lt "$wait_no_error_end" ] || return 1
        sleep 0.5
    done
}
op() {
    log "op $*"
    timeout 8 odindb-send -s camera -m "$@" >> "$LOG" 2>&1 || { log "op_fail $* err=$(err)"; return 1; }
    log "op_ok $* err=$(err)"
}
IDLE=do_exposure_active,do_exposure_extended_active,do_exposure_extended2_active,find_focus_active,zoom_active
STATE=live_view_state,liveview_transport_mode_current,stream_group,crop_mode_current
# odindb keeps answering field queries after its service dies, so a reply only
# counts while a camera-service process is actually alive.
service_up() { [ -n "$(pidof camera-service 2>/dev/null)" ]; }
# All waits are bounded by wall time, not iteration count: a dead service makes each query slow.
wait_idle() {
    wait_idle_end=$(( $(uptime_s) + ${1:-20} ))
    while :; do
        cancel_enter_now
        r=$(timeout 3 odindb-send -s camera -p "$BUSY,$IDLE,exposures_processing_counter" 2>/dev/null)
        c=$(printf '%s\n' "$r" | grep -c ' = false$')
        service_up && [ "$c" = 10 ] && printf '%s\n' "$r" | grep -qx 'exposures_processing_counter = 0' && return 0
        [ "$(uptime_s)" -lt "$wait_idle_end" ] || { log "busy_timeout $(printf '%s' "$r" | grep -v ' = false$' | tr '\n' ' ')"; return 1; }
        sleep 0.1
    done
}
# Same gate as the proven controller's normal_state.
wait_normal() {
    wait_normal_end=$(( $(uptime_s) + $1 ))
    while :; do
        cancel_enter_now
        r=$(timeout 3 odindb-send -s camera -p "$STATE" 2>/dev/null)
        service_up &&
        printf '%s\n' "$r" | grep -qx 'liveview_transport_mode_current = E_LiveviewTransportMode_None(0)' &&
        printf '%s\n' "$r" | grep -qx 'crop_mode_current = E_CropMode_None(0)' &&
        printf '%s\n' "$r" | grep -Eqx "stream_group = $G_NORMAL" && return 0
        [ "$(uptime_s)" -lt "$wait_normal_end" ] || { log "normal_timeout $(printf '%s' "$r" | tr '\n' ' ')"; return 1; }
        sleep 0.2
    done
}
# A rejected set_live_view changes nothing, so retrying while the service settles is safe.
# It also answers "Ignoring set live view" while an error holds its state machine (see enter).
live_view() {
    live_view_end=$(( $(uptime_s) + 15 ))
    while :; do
        r=$(timeout 8 odindb-send -s camera -m set_live_view "$1" 2>&1); rc=$?
        log "op set_live_view $1 rc=$rc err=$(err) $(printf '%s' "$r" | tr '\n' ' ')"
        [ "$rc" = 0 ] && return 0
        printf '%s\n' "$r" | grep -Eq 'Invalid system state|Ignoring set live view' &&
            [ "$(uptime_s)" -lt "$live_view_end" ] || return 1
        sleep 0.5; wait_idle 10 || return 1
    done
}
# Early after boot the owned service can answer set_live_view Ok and still never build
# the still group; asking again once it has settled works, and costs far less than a restore.
live_on() {
    live_view true && wait_idle && wait_field stream_group 'E_StreamGroup_Still16bit\(0\)' 8 && return 0
    # The vendor HAL has crashed the service in this first live view after boot; asking a
    # dead service again only runs out every timeout before the restore that recovers it.
    # crash_dump holds the process for a moment after the bus has dropped it.
    if printf '%s' "$r" | grep -q 'disconnected from message bus'; then
        live_on_end=$(( $(uptime_s) + 5 ))
        while [ -n "$(owned_pid)" ] && [ "$(uptime_s)" -lt "$live_on_end" ]; do sleep 0.1; done
    fi
    [ -n "$(owned_pid)" ] || { log owned_service_died; return 1; }
    # Still ignored after live_view's own retries: the error state dropping it has outlasted
    # another round here every time.
    printf '%s' "$r" | grep -q 'Ignoring set live view' && { log live_view_ignored; return 1; }
    log live_on_retry
    live_view false; wait_idle
    live_view true && wait_idle && wait_field stream_group 'E_StreamGroup_Still16bit\(0\)' 10
}
# $2 is an extended regex matched against the whole value; $3 is seconds.
wait_field() {
    wait_field_end=$(( $(uptime_s) + $3 ))
    while :; do
        cancel_enter_now
        v=$(field "$1")
        printf '%s\n' "$v" | grep -Eqx "$2" && return 0
        [ "$(uptime_s)" -lt "$wait_field_end" ] || { log "wait_fail $1 want=$2 got=$v"; return 1; }
        sleep 0.1
    done
}
svc_gone() {
    svc_gone_end=$(( $(uptime_s) + 8 ))
    while [ "$(getprop "init.svc.$1")" != stopped ] || [ -n "$(pidof "$1" 2>/dev/null)" ]; do
        [ "$(uptime_s)" -lt "$svc_gone_end" ] || return 1; sleep 0.1
    done
}
status_field() { sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "$LIVE/status.json" 2>/dev/null; }
next_seq() { s=$(cat "$LIVE/seq" 2>/dev/null || echo 0); s=$((s+1)); echo "$s" > "$LIVE/seq"; echo "$s"; }
send() {
    s=$(next_seq)
    printf '%s %s\n' "$s" "$1" > "$LIVE/command.tmp" && mv "$LIVE/command.tmp" "$LIVE/command"
    send_end=$(( $(uptime_s) + ${2:-30} ))
    while [ "$(status_field seq_ack)" != "$s" ]; do
        [ "$(uptime_s)" -lt "$send_end" ] || { log "ack_timeout $s $1"; return 1; }
        sleep 0.1
    done
}
release_receiver() {
    send "$@" || return 1
    receiver_state=$(status_field state)
    receiver_error=$(status_field error)
    case "$receiver_state/$receiver_error" in idle/0|saved/0) return 0;; esac
    log "receiver_release_failed command=$1 state=$receiver_state error=$receiver_error"
    return 1
}
verify() { printf '%s  %s\n' "$2" "$1" | sha256sum -c - >/dev/null 2>&1; }
owned_pid() {
    p=$(cat "$LIVE/service.pid" 2>/dev/null || true)
    [ -n "$p" ] && [ -d "/proc/$p" ] && [ "$(readlink "/proc/$p/exe")" = "$SERVICE" ] &&
        tr "\0" "\n" < "/proc/$p/environ" | grep -Fxq "LD_PRELOAD=$PRELOAD" && echo "$p"
}

# camera-test exits when camera-service goes away and init then kills its whole
# cgroup, so a launcher inside it must first be moved to a cgroup that survives.
escape_cgroup() {
    tc=$(grep cpuacct /proc/$(pidof camera-test)/cgroup 2>/dev/null | cut -d: -f3)
    [ -n "$tc" ] && [ "$(grep cpuacct /proc/$$/cgroup | cut -d: -f3)" = "$tc" ] || return 0
    echo $$ > "$HOME_DIR/session.pid"
    escape_cgroup_end=$(( $(uptime_s) + 15 ))
    while [ "$(grep cpuacct /proc/$$/cgroup | cut -d: -f3)" = "$tc" ]; do
        [ "$(uptime_s)" -lt "$escape_cgroup_end" ] || { log launcher_in_camera_test_cgroup; return 1; }
        sleep 0.1
    done
    log "migrated cgroup=$(grep cpuacct /proc/$$/cgroup | cut -d: -f3)"
}

pref_log() { log "preference $*"; }
pref_daemon_start() {
    [ "$TRIAL_VOT" = 1 ] || return 0
    p=$(owned_pid);[ -n "$p" ] || return 1
    [ ! -e "$LIVE/video-afc.stop" ] || return 1
    pref_generation=;IFS= read -r pref_generation < "${PREF_UUID_PATH:-/proc/sys/kernel/random/uuid}" || return 1
    case "$pref_generation" in ''|*[!0-9a-f-]*) return 1;; esac
    [ "${#pref_generation}" -eq 36 ] || return 1
    printf '%s\n' "$pref_generation" > "$LIVE/vot-pref-generation.tmp" &&
        mv "$LIVE/vot-pref-generation.tmp" "$LIVE/vot-pref-generation" || return 1
    X2V_PREF_GENERATION="$pref_generation" toybox nohup sh "$PREF_DAEMON" "$p" > "$HOME_DIR/vot-pref.log" 2>&1 < /dev/null &
    pref_pid=$!
    printf '%s\n' "$pref_pid" > "$LIVE/vot-pref.pid.tmp" && mv "$LIVE/vot-pref.pid.tmp" "$LIVE/vot-pref.pid" || return 1
}
pref_daemon_stop() {
    # Revoke this generation permanently before considering any writer idle.
    # A child scheduled after a later start retains its old generation.
    [ -e "$LIVE/video-afc.stop" ] || { pref_log stop_marker_missing;return 1; }
    rm -f "$LIVE/vot-pref-generation" || return 1
    n=0
    while [ "$n" -lt "${PREF_DRAIN_TICKS:-25}" ]; do
        p=;IFS= read -r p 2>/dev/null < "$LIVE/vot-pref.pid" || true
        busy=0
        case "$p" in
          ''|*[!0-9]*) ;;
          *)
            if [ -d "${PREF_PROC:-/proc}/$p" ]; then
                # Proc cmdline may remain readable through a stale FD after
                # the daemon exits; never let a hung reader block teardown.
                # If the PID still exists when a read fails, preserve the
                # conservative busy result until it disappears or the lease ends.
                if cmd=$(timeout 1 tr '\000' ' ' < "${PREF_PROC:-/proc}/$p/cmdline" 2>/dev/null); then
                    case "$cmd" in *x2v_vot_preference_daemon_202611*) busy=1;; esac
                elif [ -d "${PREF_PROC:-/proc}/$p" ]; then
                    busy=1
                fi
            fi;;
        esac
        # The stop marker was already published. Any child scheduled after
        # this check uses store_guarded and must refuse to begin a write.
        if [ "$busy" = 0 ] && "$PREF_ATOMIC" check >/dev/null 2>&1; then
            rm -f "$LIVE/vot-pref.pid"
            return 0
        fi
        n=$((n+1));sleep "${PREF_DRAIN_SLEEP:-.1}"
    done
    pref_log daemon_or_writer_busy
    return 1
}

video_af_stop() {
    [ "$TRIAL_VOT" != 1 ] || touch "$LIVE/mf-ml-allow-stop"
    [ "${AF_STOPPED:-0}" = 0 ] || return 0
    AF_STOPPED=1
    touch "$LIVE/video-afc.stop"
    pref_daemon_stop || PREF_DAEMON_UNSAFE=1
    n=0
    while [ -s "$LIVE/video-afc.pid" ] && [ "$n" -lt 20 ]; do
        n=$((n+1)); sleep .1
    done
    [ -z "$(owned_pid)" ] || timeout 1 odindb-send -s camera -m stop_session >> "$LOG" 2>&1 || true
}
video_af_start() {
    [ -f "$HOME_DIR/af-diagnostic-pause" ] && return 0
    rm -f "$LIVE/video-afc.stop" "$LIVE/video-afc.pid"
    p=$(owned_pid)
    [ -n "$p" ] || return 1
    toybox nohup sh /blackbox/x2v-shutter-20261213a/af-watch.sh "$p" > "$HOME_DIR/video-afc.log" 2>&1 < /dev/null &
    log "video_af_watch pid=$! owner=$p"
}


stop_child_ml() {
    [ "$TRIAL_VOT" = 1 ] && [ -f "$LIVE/vot-session-up" ] || return 0
    rm -f "$LIVE/vot-session-up"
    [ -z "$(owned_pid)" ] || timeout 1 odindb-send -s camera -m stop_dcam_stream 2 >> "$LOG" 2>&1 || true
}

# A parked stock service is deliberately not yet a usable photo viewfinder.
# Bounded checks use the OEM service only; no resident graph hook is changed.
fast_park_still_wanted() {
    [ "${X2V_PRODUCT_MANAGED:-0}" = 1 ] &&
        [ ! -e /tmp/x2v-product/shutdown-requested ] || return 1
    read -r fp_mode < /blackbox/x2v-native-20261011/product/mode || return 1
    [ "$fp_mode" = video ]
}
fast_park_stock_pid() {
    [ "$(getprop init.svc.camera-service)" = running ] || return 1
    fp_pid=$(pidof camera-service 2>/dev/null) || return 1
    case "$fp_pid" in ''|*[!0-9]*|0|1) return 1;; esac
    [ "$fp_pid" != "$FAST_WAKE_OLD_PID" ] &&
        [ "$(readlink "/proc/$fp_pid/exe")" = "$SERVICE" ] || return 1
    fp_env=$(tr '\0' '\n' < "/proc/$fp_pid/environ" 2>/dev/null) || return 1
    case "$fp_env" in *X2V_OWNED_RAW_GRAPH=*|*X2V_SOURCE_ADAPTER=*) return 1;; esac
    printf '%s\n' "$fp_pid"
}
fast_park_exact_line() {
    fp_nl='
'
    case "$fp_nl$1$fp_nl" in *"$fp_nl$2$fp_nl"*) return 0;; esac
    return 1
}
fast_park_process_cookie() {
    read -r fp_stat < "/proc/$1/stat" || return 1
    set -- ${fp_stat##*) }
    [ "$#" -ge 20 ] && [ "$1" != Z ] || return 1
    shift 19
    printf '%s\n' "$1"
}
fast_park_native_state() {
    # Never infer engine state from a stopped frame counter. These properties
    # are read from the new stock PID, after native receiver quit and PID retirement.
    fast_park_still_wanted || return 1
    fp_stock_before=$(fast_park_stock_pid) || return 1
    fp_cookie=$(fast_park_process_cookie "$fp_stock_before") || return 1
    fp_power=$(timeout 2 odindb-send -s system -p system_state 2>/dev/null) || return 1
    fast_park_exact_line "$fp_power" 'system_state = E_SystemState_Active(1)' || return 1
    fp_camera=$(timeout 2 odindb-send -s camera -p "$STATE,$BUSY,$IDLE,exposures_processing_counter" 2>/dev/null) || return 1
    for fp_line in 'live_view_state = E_LiveViewState_Off(0)' \
        'stream_group = E_StreamGroup_Max(255)' \
        'liveview_transport_mode_current = E_LiveviewTransportMode_None(0)' \
        'crop_mode_current = E_CropMode_None(0)' \
        'exposures_processing_counter = 0' \
        'setup_dcam_stream_group_active = false' 'start_dcam_stream_active = false' \
        'stop_dcam_stream_active = false' 'teardown_current_dcam_stream_group_active = false' \
        'set_live_view_active = false' 'do_exposure_active = false' \
        'do_exposure_extended_active = false' 'do_exposure_extended2_active = false' \
        'find_focus_active = false' 'zoom_active = false'; do
        fast_park_exact_line "$fp_camera" "$fp_line" || return 1
    done
    fp_store=$(timeout 2 odindb-send -s storage -p export_storage_to_pc,ptp_mode_enabled,storage_processing_counter 2>/dev/null) || return 1
    for fp_line in 'export_storage_to_pc = false' 'ptp_mode_enabled = false' 'storage_processing_counter = 0'; do
        fast_park_exact_line "$fp_store" "$fp_line" || return 1
    done
    [ "$(err)" = none ] && fast_park_still_wanted &&
        [ "$(fast_park_stock_pid)" = "$fp_stock_before" ] &&
        [ "$(fast_park_process_cookie "$fp_stock_before")" = "$fp_cookie" ] || return 1
    FAST_WAKE_STOCK_PID=$fp_stock_before
    FAST_WAKE_STOCK_COOKIE=$fp_cookie
}
fast_park_snapshot() {
    # RELEASED is only set by the baseline receiver quit path after its
    # idle/0 or saved/0 acknowledgement. A forced old-process kill and a
    # surviving PID both make the park ineligible.
    [ "${RELEASED:-0}" = 1 ] && [ "${FAST_WAKE_FORCED:-0}" = 0 ] &&
        [ "${PREF_DAEMON_UNSAFE:-0}" = 0 ] &&
        [ -n "${FAST_WAKE_OLD_PID:-}" ] && [ ! -d "/proc/$FAST_WAKE_OLD_PID" ] &&
        [ "${X2V_FPS:-}" = "$FPS" ] && fast_park_still_wanted || return 1
    if [ "$TRIAL_VOT" = 1 ]; then
        pref_restore || return 1
        FAST_WAKE_PREFS=1
    fi
    # Preserve the normal focus-mode rollback ordering if that setter is
    # needed; it was originally after there was a visible stock image.
    fp_focus=$(field focus_mode)
    [ -n "$fp_focus" ] || return 1
    if [ "$fp_focus" = 'E_FocusModes_Afc(4)' ]; then
        fp_prior=$(cat "$HOME_DIR/photo-focus-mode" 2>/dev/null)
        case "$fp_prior" in E_FocusModes_Afs\(*) return 1;; esac
    fi
    fast_park_native_state || return 1
    printf '%s %s\n' "$FAST_WAKE_STOCK_PID" "$FAST_WAKE_STOCK_COOKIE" > "$LIVE/wake-stock-parked.tmp" &&
        mv -f "$LIVE/wake-stock-parked.tmp" "$LIVE/wake-stock-parked"
}

restore_stock() {
    FAST_WAKE_PARKED=0 FAST_WAKE_FORCED=0 FAST_WAKE_PREFS=0
    rm -f "$LIVE/wake-stock-parked" "$LIVE/wake-stock-parked.tmp"
    ENTERING=0
    rm -f "$LIVE/photo-ready"
    video_af_stop
    stop_child_ml
    log restore_begin
    p=$(owned_pid)
    if [ -n "$p" ]; then
        # Stop the RAW graph through the service only while it is actually streaming;
        # stop_dcam_stream with nothing running took the service down.
        if [ "$(field stream_group)" = "$G13" ]; then
            # The receiver refuses group changes until released; if it cannot ack, the kill below still ends it.
            [ "${RELEASED:-0}" = 1 ] || [ ! -f "$LIVE/status.json" ] || release_receiver release 3 || true
            op stop_dcam_stream 0 && wait_idle 10
            op stop_dcam_stream 1 && wait_idle 10
            op teardown_current_dcam_stream_group && wait_idle 10
        fi
        kill -TERM "$p"
        restore_stock_end=$(( $(uptime_s) + 6 ))
        while [ -d "/proc/$p" ] && [ "$(uptime_s)" -lt "$restore_stock_end" ]; do sleep 0.1; done
        [ -d "/proc/$p" ] && { FAST_WAKE_FORCED=1; log service_kill; kill -KILL "$p"; sleep 0.5; }
    fi
    if [ "${1:-}" = usb ] && [ -n "$p" ] && [ -d "/proc/$p" ]; then
        log usb_source_exit_unconfirmed
        return 8
    fi
    rm -f "$LIVE/service.pid" "$LIVE/fullpress" "$LIVE/view"
    [ -z "$(pidof camera-service 2>/dev/null)" ] || [ "$(getprop init.svc.camera-service)" = running ] ||
        log "foreign_camera_service $(pidof camera-service)"
    [ "$(getprop init.svc.camera-service)" = running ] || setprop ctl.start camera-service
    photo_ok=0
    if [ "${1:-}" != usb ]; then
        if wait_normal 40 && wait_idle 20; then
            drive_restore || log drive_restore_pending
            if [ "${1:-}" = wake ] && fast_park_snapshot; then
                FAST_WAKE_PARKED=1
                log "restore_wake_stock_parked pid=$FAST_WAKE_STOCK_PID"
            elif live_view true && wait_idle 20; then
                photo_ok=1
            fi
        fi
    else
        # While Code40 waits for the user's choice, stock live view can be
        # blocked. Let the supervisor separately require stock PID/ownership.
        log restore_usb_no_forced_liveview
    fi
    if [ "$FAST_WAKE_PARKED" = 0 ] && [ "$(field focus_mode)" = 'E_FocusModes_Afc(4)' ]; then
        prior=$(cat "$HOME_DIR/photo-focus-mode" 2>/dev/null)
        case "$prior" in E_FocusModes_Afs\(*)
            value=$(printf '%s' "$prior" | sed 's/.*(//;s/).*//')
            timeout 2 odindb-send -s camera -p focus_mode -- "$value" >> "$LOG" 2>&1 || true;;
        esac
    fi
    if [ "$photo_ok" = 1 ]; then
        if [ "${1:-}" = "" ] && [ "${RELEASED:-0}" = 1 ] &&
           [ -n "$p" ] && [ ! -d "/proc/$p" ] &&
           [ "$(getprop init.svc.camera-service)" = running ] &&
           [ "$(field stream_group)" = 'E_StreamGroup_Still16bit(0)' ] &&
           [ "$(field live_view_state)" = 'E_LiveViewState_Active(1)' ] &&
           [ "$(field forward_input_events)" = 'E_CameraKeyOption_Override(3)' ]; then
            timeout 3 odindb-send -s camera -p forward_input_events -- 0 >> "$LOG" 2>&1 || log photo_input_restore_failed
            log "photo_input_restore $(field forward_input_events)"
        fi
        echo ready > "$LIVE/photo-ready.tmp" && mv "$LIVE/photo-ready.tmp" "$LIVE/photo-ready"
    fi
    if [ "$TRIAL_VOT" = 1 ] && [ "$FAST_WAKE_PREFS" = 0 ]; then
        if [ "${PREF_DAEMON_UNSAFE:-0}" = 1 ]; then log preference_daemon_still_running
        else pref_restore || log preference_restore_pending; fi
    fi
    echo down > "$LIVE/session"
    rm -f "$LIVE/mf-ml-allow-stop"
    log "restore_end group=$(field stream_group) live=$(field live_view_state) gui=$(getprop init.svc.camera-gui) photo_ready=$photo_ok"
    [ "$photo_ok" = 1 ] || [ "$FAST_WAKE_PARKED" = 1 ] || [ "${1:-}" = usb ]
}

# Power-off and reboot stay in PrepareShutdown while the owned service runs: only the
# stock one lets them through. Hand the camera back without the live-view round trip.
shutdown_fast() {
    ENTERING=0
    video_af_stop
    stop_child_ml
    log shutdown_begin
    [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] && release_receiver quit 5
    p=$(owned_pid)
    if [ -n "$p" ]; then
        kill -TERM "$p"
        shutdown_end=$(( $(uptime_s) + 4 ))
        while [ -d "/proc/$p" ] && [ "$(uptime_s)" -lt "$shutdown_end" ]; do sleep 0.1; done
        [ -d "/proc/$p" ] && { log service_kill; kill -KILL "$p"; }
    fi
    rm -f "$LIVE/service.pid"
    [ "$(getprop init.svc.camera-service)" = running ] || setprop ctl.start camera-service
    echo down > "$LIVE/session"
    rm -f "$LIVE/mf-ml-allow-stop"
    log "shutdown_end svc=$(getprop init.svc.camera-service)"
}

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

# Only used on entry after the owned camera service has been verified.
# The camera controller can start a still before the forwarded key arrives.
# The OEM delayed drive disallows FastCapture. With Override the key still
# goes to the existing native shutter counter. Never start a timer here.
GUARD_ORIG=/blackbox/x2v-native-20261011/video/drive-before-video
drive_read() {
    dg_line=$(timeout 2 odindb-send -s camera -p drive_mode 2>/dev/null) || return 1
    case "$dg_line" in
        "drive_mode = E_DriveModes_"*"("[0-7]")") ;;
        *) return 1;;
    esac
    dg_value=${dg_line%?}; dg_value=${dg_value##*[!0-9]}
    [ "$dg_value" != 2 ] || [ "$dg_line" = 'drive_mode = E_DriveModes_SelfTimer(2)' ]
}
drive_write() {
    timeout 2 odindb-send -s camera -p drive_mode -- "$1" >/dev/null 2>&1 || return 1
    dg_retry=0
    while [ "$dg_retry" -lt 5 ]; do
        drive_read && [ "$dg_value" = "$1" ] && return 0
        sleep .1; dg_retry=$((dg_retry+1))
    done
    return 1
}
drive_guard() {
    drive_read || return 1
    [ "$dg_value" = 2 ] && return 0
    # Before the first mutation, retain the user's actual selection across
    # process death and power cycling, outside /tmp. Do not save the guard.
    printf '%s\n' "$dg_value" > "$GUARD_ORIG.new" &&
        mv -f "$GUARD_ORIG.new" "$GUARD_ORIG" || return 1
    log "drive_guard original=$dg_value"
    drive_write 2
}
drive_restore() {
    [ -f "$GUARD_ORIG" ] || return 0
    IFS= read -r dg_orig < "$GUARD_ORIG" || return 1
    case "$dg_orig" in 0|1|3|4|5|6|7) ;; *) return 1;; esac
    drive_read || return 1
    # A new explicit choice from the native drive grid takes precedence.
    if [ "$dg_value" = 2 ]; then drive_write "$dg_orig" || return 1; fi
    log "drive_restored value=$dg_value"
    rm -f "$GUARD_ORIG"
}

arm_video_keys() {
    drive_guard || return 1
    [ -f "$LIVE/fullpress" ] && [ "$(cat "$LIVE/fullpress")" = 1 ] || return 1
    timeout 3 odindb-send -s camera -p forward_input_events -- 3 >/dev/null 2>&1 &&
        wait_field forward_input_events 'E_CameraKeyOption_Override\(3\)' 3
}
enter() {
    ENTERING=1; ENTER_CANCELLED=0
    [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] && { echo up; return 0; }
    mkdir -p "$LIVE" "$HOME_DIR" "$CLIPS"
    touch "$LIVE/video-afc.stop"
    pref_daemon_stop || { log preference_previous_writer_busy; echo down > "$LIVE/session"; return 4; }
    rm -f "$LIVE/mf-ml-allow-stop"
    [ -f "$LOG" ] && mv -f "$LOG" "$LOG.1"
    verify "$SP" "$SP_SHA" && verify "$CONF" "$CONF_SHA" || { log bad_graph_files; return 4; }
    [ -z "$LIB_SHA" ] || verify "$LIB" "$LIB_SHA" || { log bad_lib; return 4; }
    [ "$TRIAL_VOT" != 1 ] || verify "$OBSERVER" "$OBSERVER_SHA" || return 4
    [ "$TRIAL_VOT" != 1 ] || verify "$GUARD" "$GUARD_SHA" || return 4
    verify "$PREF_HELPER" "c11ac5ee82086aa26b572078dedc603b4e753c10918f6c65e55444f8d167570d" || return 4
    verify "$PREF_DAEMON" "2ae7cc3c2f7d152b72ffe0cafcf21df968e7e95b6939f39f7bf90c0e3abab910" || return 4
    verify "$PREF_ATOMIC" "62901af6a1e4e77a4b77f9d66f3f3597b7381517f1fd56502b5e47eea426f6a8" || return 4
    verify "$ENTRY" "$ENTRY_SHA" || { log bad_capture_entry; return 4; }
    verify "$AF_INTENT_HELPER" "$AF_INTENT_SHA" || { log bad_af_intent_helper; return 4; }
    [ "$(getprop init.svc.camera-service)" = running ] || { log stock_not_running; return 4; }
    echo 0 > "$LIVE/seq"; echo "0 none" > "$LIVE/command"
    rm -f "$LIVE/vot-state.json" "$LIVE/vot-trace.jsonl" "$LIVE/vot-session-up"
    rm -f "$LIVE/vot-pref-request" "$LIVE/vot-pref-ack" "$LIVE/vot-pref.pid"
    rm -f "$LIVE/status.json" "$LIVE/preview.ppm" "$LIVE/preview.gen" "$LIVE/shutter" "$LIVE/fullpress"
    printf '0\n' > "$LIVE/shutter" || { log shutter_init_failed; echo down > "$LIVE/session"; return 4; }
    # The GUI hides its own viewfinder image over the display plane.
    echo "$VIEW" > "$LIVE/view"
    echo entering > "$LIVE/session"
    critical && { log "enter_refused error=$(err)"; echo down > "$LIVE/session"; return 8; }
    # 40, the "USB connected" prompt: right after boot the owned service ignored every live view
    # request while it waited, and the enter ran out its retries and restored, a minute of work;
    # answered, the enter takes ~15 s. 11 tells the supervisor to ask again shortly.
    case "$(err)" in 40/*) log usb_prompt_pending; echo down > "$LIVE/session"; return 11;; esac
    cancel_enter && { echo down > "$LIVE/session"; return 12; }
    log "enter gui_mode=$GUI_MODE view=$VIEW cgroup=$(grep cpuacct /proc/$$/cgroup | cut -d: -f3)"
    escape_cgroup || { echo down > "$LIVE/session"; return 7; }
    # An error waiting to be acknowledged holds the camera's state machine in its error state,
    # which drops every set_live_view; answering it on screen clears it.
    wait_no_error 30 || log "error_pending err=$(err)"
    field focus_mode > "$HOME_DIR/photo-focus-mode"
    pref_restore || { log preference_recovery_failed; echo down > "$LIVE/session"; return 4; }
    if [ "$TRIAL_VOT" = 1 ]; then
        pref_capture || { log preference_capture_failed; pref_restore || true; echo down > "$LIVE/session"; return 4; }
    fi
    cancel_enter && { cancel_restore; return 12; }
    wait_idle
    if [ "$(field live_view_state)" = 'E_LiveViewState_Active(1)' ]; then live_view false; wait_idle; fi
    if [ "$(field stream_group)" = 'E_StreamGroup_Still16bit(0)' ]; then op teardown_current_dcam_stream_group; wait_idle; fi
    setprop ctl.stop camera-service
    svc_gone camera-service || { log stock_stop_failed; restore_stock; return 5; }
    log "stock_stopped err=$(err) system=$(timeout 3 odindb-send -s system -p system_state 2>/dev/null)"
    # Appended, so the supervisor can trim it while the service runs.
    [ -f "$HOME_DIR/service.log" ] && mv -f "$HOME_DIR/service.log" "$HOME_DIR/service.log.1"
    (
        export XDG_RUNTIME_DIR=/tmp X2V_SOURCE_ADAPTER=$ADAPTER X2V_OWNED_RAW_GRAPH=$GRAPH
        export X2V_RESIDENT=$RESIDENT
        if [ "$TRIAL_VOT" = 1 ]; then export X2V_VOT_OBSERVER=1 X2V_VOT_UI=1 X2V_AF_DIAGNOSTICS=1 X2V_ML_AF_BFM=1; fi
        [ "$VIEW" = isp ] && export X2V_ISP_VIEW=1
        # At least as safe from the low-memory killer as the stock service (-100): started from
        # some other shell it would inherit that shell's score, 200 from camera-test.
        read adj < /proc/self/oom_score_adj
        [ "$adj" -gt -100 ] && echo -100 > /proc/self/oom_score_adj
        # Own session: the service must not share a process group with this script.
        exec setsid sh -c 'LD_PRELOAD=$1 exec "$2"' x2v "$PRELOAD" "$SERVICE" 5<"$SP" 6<"$CONF"
    ) >> "$HOME_DIR/service.log" 2>&1 &
    enter_end=$(( $(uptime_s) + 5 ))
    until p=$(pidof camera-service 2>/dev/null) && [ -n "$p" ]; do
        [ "$(uptime_s)" -lt "$enter_end" ] || { log owned_service_missing; restore_stock; return 6; }
        sleep 0.1
    done
    echo "$p" > "$LIVE/service.pid"
    log "owned_service pid=$p pgid=$(cut -d' ' -f5 /proc/$p/stat) self_pgid=$(cut -d' ' -f5 /proc/$$/stat)"
    ok=1
    wait_normal 40 && wait_idle || ok=0
    log "owned_ready err=$(err) system=$(timeout 3 odindb-send -s system -p system_state 2>/dev/null)"
    cancel_enter && { cancel_restore; return 12; }
    # Before live_on / group13 and before the ordinary AF watcher: drain
    # inherited target state under the existing preference recovery ledger.
    if [ "$ok" = 1 ]; then
        if . "$AF_INTENT_HELPER" && af_intent_clear_at_entry "$p"; then :
        else log af_intent_entry_failed; ok=0; fi
    fi
    cancel_enter && { cancel_restore; return 12; }
    # Same native order as the proven controller: one normal live view, quiesce to Max, then group13.
    [ "$ok" = 1 ] && drive_guard || ok=0
    [ "$ok" = 1 ] && live_on || ok=0
    [ "$ok" = 1 ] && live_view false && wait_idle || ok=0
    if [ "$ok" = 1 ] && [ "$(field stream_group)" = 'E_StreamGroup_Still16bit(0)' ]; then
        op teardown_current_dcam_stream_group && wait_idle || ok=0
    fi
    [ "$ok" = 1 ] && wait_field stream_group 'E_StreamGroup_Max\(255\)' 8 || ok=0
    # Claim the native half and full override in the owned service before building
    # the video graph, then recheck before publishing session readiness.
    if [ "$ok" = 1 ]; then
        if arm_video_keys; then
            log video_keys_guard_armed
        else
            log video_keys_guard_failed_no_ack; ok=0
        fi
    fi
    [ "$ok" = 1 ] && op setup_dcam_stream_group 13 && wait_idle &&
        wait_field stream_group 'E_StreamGroup_LiveviewRawCalib\(13\)' 8 || ok=0
    enter_end=$(( $(uptime_s) + 10 ))
    while [ "$ok" = 1 ] && [ "$(status_field state)" != idle ]; do
        [ "$(uptime_s)" -lt "$enter_end" ] || { log "receiver_not_idle state=$(status_field state)"; ok=0; break; }
        sleep 0.1
    done
    if [ "$ok" != 1 ]; then
        e=$(err)
        log "enter_failed err=$e"
        if [ "$ENTER_CANCELLED" = 1 ]; then cancel_restore; return 12; fi
        restore_stock
        [ "$e" = none ] && return 6
        return 10
    fi
    cancel_enter && { cancel_restore; return 12; }
    [ "$TRIAL_VOT" != 1 ] || touch "$LIVE/vot-session-up"
    # The encoder takes ~150 MB of ION. Opened by the first clip, the kernel reclaimed
    # memory while that clip recorded and it dropped frames; a failure here only defers it.
    send prep 15 && [ "$(status_field encoder_ready)" = 1 ] || log prep_deferred
    # The stock GUI shows its viewfinder screen only while the service reports live view active;
    # with live view off it parks on the control screen, over the picture and with the shutter
    # going to stills. With group13 streaming the guard absorbs the stock live-view entry, so
    # this only sets that state, as a half press would. Once: while the "USB connected" prompt
    # waits, every attempt is ignored; the GUI asks again when the prompt is answered.
    r=$(timeout 8 odindb-send -s camera -m set_live_view true 2>&1) && wait_idle 10 ||
        log "live_view_shown_failed $(printf '%s' "$r" | tr '\n' ' ' | cut -c1-80)"
    cancel_enter && { cancel_restore; return 12; }
    if ! ensure_owned_isp_preview "$p"; then
        log isp_preview_not_ready
        if [ "$ENTER_CANCELLED" = 1 ]; then cancel_restore; return 12; fi
        restore_stock
        return 6
    fi
    # A GUI focus change during entry can replace the requested mode. Do not
    # announce ready unless the owned input policy is again acknowledged.
    if ! arm_video_keys; then
        log video_keys_guard_failed_before_publish
        restore_stock
        return 6
    fi
    echo "$FPS" > "$LIVE/fps"
    rm -f "$LIVE/drive-lost"
    echo up > "$LIVE/session"
    video_af_start
    pref_daemon_start
    log "enter_ok fps_lines=$(grep -c X2V_SOURCE_FPS "$HOME_DIR/service.log")"
    echo up
}

rec() {
    [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] || return 3
    case "${1:-prores_raw}" in
        prores_raw) p=PRR;;
        h264) p=H264;;
        dng) p=DNG;;
        *) log "rec_bad_codec $1"; return 2;;
    esac
    if [ "$p" = PRR ]; then
        d=$(x2v_new_prr_dir) || return 4
    else
        d=$CLIPS/X2V_${p}_$(date +%Y%m%d_%H%M%S)
        mkdir -p "$d" || return 4
    fi
    send "rec $d ${1:-prores_raw}" 15 || return 5
    [ "$(status_field state)" = recording ] || { log "rec_rejected state=$(status_field state) error=$(status_field error)"; return 6; }
    echo "$d"
}

stop_clip() {
    c=$(status_field clip)
    send stop 40 || return 5
    # The ack lands before the MOV is finalized and last_clip is published.
    stop_clip_end=$(( $(uptime_s) + 40 ))
    while [ -n "$c" ] && [ "$(status_field last_clip)" != "$c" ]; do
        [ "$(uptime_s)" -lt "$stop_clip_end" ] || { log "finalize_timeout $c"; return 6; }
        sleep 0.1
    done
    c=$(status_field last_clip)
    case "$c" in
        "$CLIPS/.x2v-staging/"X2V_PRR_*) x2v_publish_prr "$c";;
        *) printf '%s\n' "$c";;
    esac
}

for s in HUP INT QUIT PIPE TERM USR1 USR2 ALRM; do trap "log sig_$s; exit 9" $s; done
case "${1:-}" in
    enter) enter;;
    rec) rec "${2:-}";;
    stop) stop_clip;;
    exit) escape_cgroup || exit 7
          if [ "${2:-}" = wake ]; then
              video_af_stop
              FAST_WAKE_OLD_PID=$(owned_pid)
              if [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] &&
                 [ "$(status_field state)" = idle ] &&
                 [ -n "$FAST_WAKE_OLD_PID" ] && release_receiver quit 8; then
                  RELEASED=1
                  restore_stock wake
              else
                  log restore_wake_fallback_no_quit
                  restore_stock
              fi
              exit $?
          fi
          if [ "${2:-}" = usb ]; then
              # Accept only a real idle lease. A failed receiver quit must not
              # become permission to lend the disk by killing its writer.
              [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] || exit 8
              [ "$(status_field state)" = idle ] || exit 8
              [ -n "$(owned_pid)" ] || exit 8
              release_receiver quit 8 || exit 8
              RELEASED=1
              restore_stock usb
              exit $?
          fi
          video_af_stop
          # quit also releases the guard; a dead service has nothing to finalize.
          [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] && [ -n "$(owned_pid)" ] && release_receiver quit 8 && RELEASED=1
          restore_stock;;
    shutdown) shutdown_fast;;
    status) cat "$LIVE/status.json";;
    *) echo "usage: enter|rec|stop|exit|shutdown|status" >&2; exit 2;;
esac
