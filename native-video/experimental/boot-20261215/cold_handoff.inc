# This is an actual power-on entry, not an ADB/hot reload. The original
# init starts core services twice. Wait for the later auxiliary phase and
# persistent settings; no fixed delay and never race the original GUI.
cold_owner() {
    timeout 2 dbus-send --system --print-reply --reply-timeout=550 \
        --dest=org.freedesktop.DBus /org/freedesktop/DBus \
        "org.freedesktop.DBus.$1" string:com.hasselblad.gui 2>/dev/null
}
cold_class_ready() {
    [ "$(getprop ro.persistent_properties.ready)" = true ] || return 1
    stamp=$(getprop ro.boottime.camera-test)
    case "$stamp" in ''|0|*[!0-9]*) return 1;; esac
}
cold_yield() {
    now; deadline=$((NOW+14))
    until cold_class_ready;do
        now; [ "$NOW" -lt "$deadline" ] || { log cold_class_timeout; return 1; }
        sleep .12
    done
    [ ! -e "$RUN/shutdown-requested" ] && [ ! -e "$PROD/disable" ] &&
        [ "$(getprop init.svc.camera-gui)" = running ] &&
        [ "$(getprop init.svc.camera-service)" = running ] &&
        [ "$(getprop persist.hbl.touchtest)" = 0 ] || return 1
    # Do not displace a different display client or a diagnostic screen.
    old=$(pidof camera-gui) || return 1
    valid_pid "$old" && [ "/proc/$old/exe" -ef "$GUI" ] || return 1
    owner=$(cold_owner GetConnectionUnixProcessID) || return 1
    case "$owner" in *"uint32 $old") ;; *) log owner_mismatch; return 1;; esac
    [ "$(pidof camera-gui)" = "$old" ] && [ ! -f "$RUN/shutdown-requested" ] || return 1
    log "cold_gui_release pid=$old"
    setprop ctl.stop camera-gui || return 1
    # No forced termination. A live name still belongs to its old owner.
    now; deadline=$((NOW+5))
    while :;do
        if [ ! -d "/proc/$old" ] && [ "$(getprop init.svc.camera-gui)" = stopped ];then
            reply=$(cold_owner NameHasOwner) || reply=
            case "$reply" in
                *"boolean false") log cold_gui_released; return 0;;
            esac
        fi
        now; [ "$NOW" -lt "$deadline" ] || break
        sleep .1
    done
    log cold_gui_still_busy
    if [ "$(getprop init.svc.camera-gui)" = stopped ] &&
        [ ! -f "$RUN/shutdown-requested" ] && ! pidof camera-gui >/dev/null;then
        setprop ctl.start camera-gui
    fi
    return 1
}
# The regular supervisor still takes care of all later loss and restart.
boot_handoff=
if [ "${X2V_COLD_WINDOW:-}" = "$$" ] && [ ! -e "$RUN/state.json" ] &&
    [ ! -e "$LIVE/session" ] && [ ! -e "$PROD/disable" ];then
    cold_yield &
    boot_handoff=$!
    log "cold_class_wait"
fi
unset X2V_COLD_WINDOW
