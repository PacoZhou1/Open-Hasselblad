#!/system/bin/sh
set -eu
D=/blackbox/x2v-shutter-20261217a7
Q=/blackbox/x2v-shutter-20261216d2/supervisor.sh
R=/blackbox/x2v-shutter-20261217a7/supervisor.sh
STUB=/blackbox/x2v-shutter-20261217a7/launch.sh
S=/tmp/x2v-product/state.json
C=/tmp/x2v-product/gui.cmd
P=/blackbox/x2v-native-20261011/product
launched=0; result=INCOMPLETE
get() { sed -n "s/.*\"$1\":\"\{0,1\}\([^,\"}]*\).*/\1/p" "${2:-$S}"; }
now() { read t dummy </proc/uptime; NOW=${t%%.*}; }
log() { read t dummy </proc/uptime; printf "%s %s\n" "$t" "$*" >>"$D/qa-events"; chmod 644 "$D/qa-events"; }
command() { printf "%s %s\n" "$(date +%s%N)" "$1" >"$C.r"; mv "$C.r" "$C"; }
photo() { [ "$(get mode)" = photo ] && [ "$(get session)" = down ] && [ "$(get photo_ready)" = true ] && [ "$(get source_pid)" = 0 ] && [ -z "$(get job_kind)" ]; }
wait_photo() { now; end=$((NOW+48)); while ! photo; do now; [ "$NOW" -lt "$end" ] || return 1; sleep .4; done; }
stop_gui() {
    photo || return 1
    pid=$(get supervisor_pid)
    case "$(tr "\000" " " </proc/"$pid"/cmdline)" in *"$Q"*|*"$R"*) ;; *) return 1;; esac
    old=$(pidof "$player")
    case "$old" in ""|*[!0-9]*|1|0) return 1;; esac
    [ "$(readlink /proc/"$old"/exe)" = "/system/bin/$player" ] || return 1
    ids="$pid $(pidof camera-gui) $old"
    kill -TERM $ids
    now; end=$((NOW+10))
    while [ -n "$(awk '$3 != "Z" {print $1}' $(for i in $ids;do echo /proc/$i/stat;done) 2>/dev/null)" ];do
        now;[ "$NOW" -lt "$end" ] || return 1;sleep .2
    done
}
launch() {
    toybox nohup setsid sh "$1" >"$D/qa-launch.log" 2>&1 </dev/null & lp=$!
    now;end=$((NOW+36))
    until [ "$(get supervisor_pid)" = "$lp" ] && photo && [ "$(get gui_ready)" = true ]; do
        now;[ "$NOW" -lt "$end" ] || return 1;sleep .4
    done
}
ready() { [ "$(get mode)" = video ] && [ "$(get session)" = up ] && [ "$(get backend_ready)" = true ] && [ -z "$(get job_kind)" ]; }

cd "$D"
sha256sum -c /blackbox/x2v-shutter-20261216d2/runtime.sha >/dev/null
case "$1" in
    test) player=x2v_prr_play_20261216d2; next="$STUB"; want="$R"; alt="$Q";;
    restore) player=x2v_prr_play_20261217a7; next="$Q"; want="$Q"; alt="$Q";;
    *) exit 1;;
esac
for n in $(seq 1 90);do [ ! -f "go-$1" ]||break;sleep .1;done
[ -f "go-$1" ] && photo && [ "$(get usb_hold)" = false ] || exit 3
cg=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$$/cgroup)
tc=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$(pidof camera-test)/cgroup)
[ -n "$cg" ] && [ "$cg" != "$tc" ] || exit 4
[ "$(ls /system/etc/x2v/x2v_product_boot_*.sh|sort|tail -1)" = /system/etc/x2v/x2v_product_boot_20261216d2.sh ] || exit 5
timeout 4 odindb-send -s error -p active_error |grep -qx 'active_error = false'
timeout 4 odindb-send -s storage -p export_storage_to_pc |grep -qx 'export_storage_to_pc = false'
[ ! -e /blackbox/x2v-native-20261011/video/drive-before-video ] || exit 8
if [ "$1" = test ]; then
    sha256sum -c tools.sha >/dev/null
    sha256sum -c runtime.sha >/dev/null
    awk '$2=="/blackbox" && $4 !~ /(^|,)noexec(,|$)/ {ok=1} END{exit !ok}' /proc/mounts
    sh ./preflight.sh stock
fi
log "changing runtime $1"
stop_gui
if ! launch "$next";then
    if ! kill -0 "$lp" 2>/dev/null && ! pidof camera-gui >/dev/null; then launch "$alt";fi
    exit 7
fi
tr "\000" " " </proc/"$lp"/cmdline | grep -Fq "$want"
gui=$(pidof camera-gui)
case "$gui" in ''|*[!0-9]*) exit 9;; esac
if [ "$1" = test ]; then
    [ "$(readlink /proc/$(pidof x2v_prr_play_20261217a7)/exe)" = "/system/bin/x2v_prr_play_20261217a7" ] || exit 11
    grep -Fq "/system/lib64/libx2v_gui_motion_20261217a7.so" "/proc/$gui/maps" || exit 10
else
    grep -Fq "/system/lib64/libx2v_gui_motion_20261216d2.so" "/proc/$gui/maps" || exit 10
fi
log "runtime $1 ready $lp"
echo READY > "runtime-$1"
