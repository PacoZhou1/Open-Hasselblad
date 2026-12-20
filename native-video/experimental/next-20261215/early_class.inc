# Start with observations of two read-only boot properties. No GUI,
# camera, mode, storage or input operations take place before the verifier.
ready_once() {
    [ "$(getprop ro.persistent_properties.ready)" = true ] || return 1
    stamp=$(getprop ro.boottime.camera-test)
    case "$stamp" in ''|0|*[!0-9]*) return 1;; esac
}
bootstrap_probe=
if [ "${X2V_COLD_WINDOW:-}" = "$$" ] && [ ! -e "$RUN/state.json" ] &&
   [ ! -e "$LIVE/session" ] && [ ! -e "$PROD/disable" ];then
    # A miss here costs no part of the post-verification readiness window.
    # No polling child can outlive an identity failure or a rejected boot.
    ready_once &
    bootstrap_probe=$!
fi
