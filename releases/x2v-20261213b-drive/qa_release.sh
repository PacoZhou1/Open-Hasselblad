#!/system/bin/sh
set -eu
D=/blackbox/x2v-shutter-20261213b
Q=/blackbox/x2v-shutter-20261213a/supervisor.sh
R=/blackbox/x2v-shutter-20261213b/supervisor.sh
STUB=/blackbox/x2v-shutter-20261213b/payload/system/etc/x2v/x2v_video_supervisor_20261213b.sh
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
case "$1" in
    test) player=x2v_prr_play_20261212b; next="$STUB"; want="$R"; alt="$Q";;
    restore) player=x2v_prr_play_20261212b; next="$Q"; want="$Q"; alt="$STUB";;
    *) exit 1;;
esac
for n in $(seq 1 90);do [ ! -f "go-$1" ]||break;sleep .1;done
[ -f "go-$1" ] && photo && [ "$(get usb_hold)" = false ] || exit 3
cg=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$$/cgroup)
tc=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$(pidof camera-test)/cgroup)
[ -n "$cg" ] && [ "$cg" != "$tc" ] || exit 4
[ "$(ls /system/etc/x2v/x2v_product_boot_*.sh|sort|tail -1)" = /system/etc/x2v/x2v_product_boot_20261213a.sh ] || exit 5
timeout 4 odindb-send -s error -p active_error |grep -qx 'active_error = false'
timeout 4 odindb-send -s storage -p export_storage_to_pc |grep -qx 'export_storage_to_pc = false'
log "changing runtime $1"
stop_gui
if ! launch "$next";then
    if ! kill -0 "$lp" 2>/dev/null && ! pidof camera-gui >/dev/null; then launch "$alt";fi
    exit 7
fi
tr "\000" " " </proc/"$lp"/cmdline | grep -Fq "$want"
log "runtime $1 ready $lp"
echo READY > "runtime-$1"
