#!/system/bin/sh
# Reversible 09a input/menu overlay, tested on the camera without replacing files on disk.
set -eu
D=/blackbox/x2v-input-20261212a
G=/blackbox/x2v-native-20261011/gui-tracking-20261118r
Q=/blackbox/x2v-standby-20261209a
P=/blackbox/x2v-native-20261011/product
S=/tmp/x2v-product/state.json
C=/tmp/x2v-product/gui.cmd
FILES='main.qml X2VMainContent.qml ExperimentalVideoUi.qml ExperimentalMenuEntry.qml'
mounted=''; replacing=0; candidate_pid=''; result=failed
get() { sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "$S"; }
now() { read t rest </proc/uptime; NOW=$(printf "%s" "$t" | cut -d. -f1); }
notice() { printf "%s\n" "$*" >"$D/status.next"; chmod 644 "$D/status.next"; mv "$D/status.next" "$D/status"; }
log() { read t rest </proc/uptime; printf "%s %s\n" "$t" "$*" >>"$D/events"; }
cam() { timeout 4 odindb-send -s camera "$@"; }
command() { printf "%s %s\n" "$(date +%s%N)" "$1" >"$C.test"; mv "$C.test" "$C"; }
photo() { [ "$(get usb_hold)" = false ] && [ "$(get mode)" = photo ] && [ "$(get session)" = down ] && [ "$(get photo_ready)" = true ] && [ "$(get source_pid)" = 0 ] && [ -z "$(get job_kind)" ]; }
wait_photo() { now; end=$((NOW+50)); while ! photo; do now; [ "$NOW" -lt "$end" ] || return 1; sleep .4; done; }
snap() { cp "$S" "$D/$1.json"; chmod 644 "$D/$1.json"; }
owned_cmd() { tr "\000" " " </proc/"$1"/cmdline 2>/dev/null; }
stop_runtime() {
    photo || return 1
    sup=$(get supervisor_pid)
    case "$sup" in ""|*[!0-9]*|0|1) return 1;; esac
    cmd=$(owned_cmd "$sup") || return 1
    case "$cmd" in *"$Q/supervisor.sh"*|*"$D/supervisor.sh"*) ;; *) return 1;; esac
    ids="$sup $(pidof camera-gui 2>/dev/null || true)"
    kill -TERM $ids 2>/dev/null || :
    now; end=$((NOW+12))
    while [ -n "$(awk '$3 != "Z" {print $1}' $(for i in $ids; do echo /proc/$i/stat; done) 2>/dev/null)" ]; do
        now; [ "$NOW" -lt "$end" ] || return 1; sleep .2
    done
}
launch() {
    toybox nohup setsid sh "$1" >>"$D/launch.log" 2>&1 </dev/null & launched=$!
    now; end=$((NOW+42))
    while [ "$(get supervisor_pid)" != "$launched" ] || [ "$(get gui_ready)" != true ] || ! photo; do
        now; [ "$NOW" -lt "$end" ] || return 1; sleep .4
    done
}
cleanup() {
    trap - EXIT INT HUP TERM
    log "cleanup result=$result"
    if [ "$replacing" = 1 ] && ! photo; then
        case "$(get phase)" in recording|starting|finalizing)
            command stop
            now; end=$((NOW+35))
            while true; do
                case "$(get phase)" in idle|saved) break;; esac
                now; [ "$NOW" -lt "$end" ] || { notice RECOVERY_RECORDING_BUSY;return; }
                sleep .4
            done;;
        esac
        command video_off
        wait_photo || { notice "RECOVERY_INCOMPLETE $result"; return; }
    fi
    if [ "$replacing" = 1 ] && [ -n "$candidate_pid" ] && [ "$(get supervisor_pid)" = "$candidate_pid" ]; then
        stop_runtime || { notice RECOVERY_CANDIDATE_RUNNING; return; }
    fi
    restore_gui || { notice RECOVERY_RESTORE_FAILED; return; }
    if [ "$replacing" = 1 ]; then
        if pidof camera-gui >/dev/null 2>&1 && [ "$(get supervisor_pid)" = "$old" ] && [ -d "/proc/$old" ]; then
            log original_never_stopped
        else
            [ ! -n "$candidate_pid" ] || ! kill -0 "$candidate_pid" 2>/dev/null || kill -TERM "$candidate_pid" 2>/dev/null || :
            launch "$Q/supervisor.sh" || { notice RECOVERY_Q_NOT_READY; return; }
        fi
        snap final
        cam -p forward_input_events,live_view_state,stream_group >"$D/final-native" 2>&1 || :
        chmod 644 "$D/final-native"
    fi
    notice "RESTORED $result"
}
restore_gui() {
    for f in $mounted; do
        cp -p "$D/original/$f" "$G/.trial-$f" && mv "$G/.trial-$f" "$G/$f" || return 1
    done
    mounted=''
    sha256sum -c "$D/baseline.sha" >/dev/null
}
cd "$D"
for n in $(seq 1 70);do [ ! -f qa.go ]||break;sleep .2;done
[ -f qa.go ] || exit 3
cg=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$$/cgroup)
tc=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$(pidof camera-test)/cgroup)
[ -n "$cg" ] && [ "$cg" != "$tc" ] && photo || exit 4
log "launch_context $cg"
sha256sum -c payload.sha >/dev/null
sha256sum -c baseline.sha >/dev/null
for f in $FILES; do
    if grep -Fq " $G/$f " /proc/self/mountinfo; then notice PREEXISTING_MOUNT; exit 11; fi
done
care=$(timeout 4 odindb-send -s error -p active_error)
printf "%s\n" "$care" | grep -qx "active_error = false" || { notice NATIVE_ERROR; exit 12; }
photo || { notice NOT_IDLE_PHOTO;exit 13; }
case "$(get phase)" in idle|saved) ;; *) notice NOT_IDLE_PHOTO;exit 14;; esac
old=$(get supervisor_pid)
case "$(owned_cmd "$old")" in *"$Q/supervisor.sh"*) ;; *) notice WRONG_BASELINE; exit 16;; esac
trap cleanup EXIT
trap 'exit 17' INT HUP TERM
mkdir "$D/original"
for f in $FILES; do cp -p "$G/$f" "$D/original/$f"; done
for f in $FILES; do
    mounted="$f $mounted"
    cp "$D/gui/$f" "$G/.trial-$f" && chmod 600 "$G/.trial-$f" && mv "$G/.trial-$f" "$G/$f" ||
        { result=atomic_replace_failed; exit 18; }
done
replacing=1
stop_runtime || { result=handoff_failed; exit 19; }
notice LOADING
launch "$D/supervisor.sh" || { candidate_pid=$launched; result=start_failed; exit 20; }
candidate_pid=$launched
# The loaded QML stays in the running GUI's engine. Restore the boot baseline now.
restore_gui || { result=restore_failed;exit 21; }
snap candidate-photo
notice "READY $candidate_pid"
now; end=$((NOW+900))
while [ ! -f "$D/done" ]; do
    now
    if [ "$NOW" -ge "$end" ]; then result=timeout;exit 0; fi
    kill -0 "$candidate_pid" 2>/dev/null || { result=supervisor_lost;exit 1; }
    sleep 1
done
result=finished
