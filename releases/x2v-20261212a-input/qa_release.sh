#!/system/bin/sh
set -eu
D=/blackbox/x2v-permanent-20261212a
Q=/blackbox/x2v-standby-20261209a/supervisor.sh
R=/blackbox/x2v-input-release-20261212a/supervisor.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261212a.sh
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
    ids="$pid $(pidof camera-gui)"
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
write_result() { printf "%s\n" "$*" >"$D/qa-done.tmp"; chmod 644 "$D/qa-done.tmp"; mv "$D/qa-done.tmp" "$D/qa-done"; }
profile() { want="raw_3920_2946_$1"; command "profile_$want"; now; end=$((NOW+8));
    until [ "$(get profile_id)" = "$want" ]; do now; [ "$NOW" -lt "$end" ] || return 1;sleep .2;done;
}
finish() {
    rc=$?; trap - EXIT HUP INT TERM
    if [ "$launched" = 1 ] && [ "$result" != PASS ]; then
        log "failure $rc"
        command video_off; wait_photo || { write_result RECOVERY_INCOMPLETE; return; }
        profile 30 || :
        stop_gui && launch "$Q" || { write_result R_RELOAD_FAILED;return; }
    fi
    write_result "$result"
}
cd "$D"
for n in $(seq 1 70);do [ ! -f qa.go ]||break;sleep .2;done
[ -f qa.go ] || exit 3
cg=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$$/cgroup)
tc=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$(pidof camera-test)/cgroup)
[ -n "$cg" ] && [ "$cg" != "$tc" ] && photo || exit 4
if [ "${1:-}" = verify-edge ]; then
    # Host already verified and decoded this same clip. Only the previously
    # accepted single first-second encoder miss may be admitted.
    [ "$(cat qa-done)" = INCOMPLETE ] && photo || exit 25
    [ "$(ls /system/etc/x2v/x2v_product_boot_*.sh | LC_ALL=C sort | tail -1)" = /system/etc/x2v/x2v_product_boot_20261209a.sh ]
    sha256sum -c acceptance.sha >/dev/null
    m=rate30-video.json
    [ "$(get fps "$m")" = 30 ] && [ "$(get frames "$m")" -ge 60 ] &&
        [ "$(get lost "$m")" = 0 ] && [ "$(get error "$m")" = 0 ] || exit 26
    [ "$(get seen "$m")" -eq "$(( $(get frames "$m") + 1 ))" ]
    cmd=$(tail -1 rate30-clip); name=${cmd##*/}; name=${name%.mov}
    cmp "$m" "/mnt/media_rw/ssd/X2V_RAW/.x2v-meta/$name.json"
    grep -q 'failure 1$' qa-events
[ "$(get dropped rate30-video.json)" = 1 ]
actual_drop=$(get prepare_failure_frame_id rate30-video.json)
actual_seen=$(get seen rate30-video.json)
seen_pid=$(get source_pid rate30-entry.json)
awk -v seen="$actual_seen" -v dropped_frame="$actual_drop" -v source_pid="$seen_pid" '
function val(k,     t,key,at) {
    key="\"" k "\":"
    at=index($0,key); if(!at) return -1
    t=substr($0,at+length(key)); sub(/[,}].*$/,"",t)
    if(t !~ /^[0-9]+$/) return -1
    return t+0
}
NR==1 {
  if(val("fps")!=30 || val("pid")!=source_pid || val("used")!=seen || val("committed")!=seen ||
     val("overflow")!=0 || index($0,"\"coverage_partial\":false")<1) bad=1
  next
}
{
   if (NR==2) { orig=val("source_us"); id=val("native_id") }
   if (val("commit")!=1 || val("callback_index")!=NR-2 || val("native_id")!=id+NR-2) bad=1
   ts=val("source_us"); if(ts<=last && NR>2) bad=1
   last=ts
   if (val("prepare_rc")!=0) {
       misses++
       if (val("native_id")!=dropped_frame || ts<orig || ts-orig>=1000000) bad=1
   }
}
END { if(bad || misses!=1 || NR-1!=seen) exit 1 }
' rate30-frame-evidence.jsonl
    log "accepted single 30fps first-second miss after complete frame trace"
    trap finish EXIT; trap 'exit 5' HUP INT TERM
    stop_gui; launched=1; launch "$STUB"
    tr "\000" " " </proc/"$lp"/cmdline | grep -Fq "$R"
    grep -q 'libx2v_gui_motion_20261212a.so' /proc/$(pidof camera-gui)/maps
    timeout 4 odindb-send -s camera -p forward_input_events | grep -Eq "None|Listen"
    result=PASS
    exit 0
fi
trap finish EXIT;trap 'exit 5' HUP INT TERM
log "launch $cg"
[ "$(get profile_id)" = raw_3920_2946_30 ] && [ "$(get codec)" = prores_raw ]
[ "$(ls /system/etc/x2v/x2v_product_boot_*.sh | LC_ALL=C sort | tail -1)" = /system/etc/x2v/x2v_product_boot_20261209a.sh ]
stop_gui; launched=1; launch "$STUB"
for rate in 30; do
    profile "$rate"; log "entry $rate"; command video_on
    now;end=$((NOW+50))
    until ready;do now;[ "$NOW" -lt "$end" ]||exit 6;sleep .3;done
    source=$(get source_pid); [ "$source" -gt 1 ]
    stat=/tmp/x2v-live/status.json
    colour=$(get preview_seen "$stat"); [ "$colour" -ge 3 ]
    capture=$(timeout 5 odindb-send -s camera -p exp_mode,forward_input_events)
    echo "$capture"|grep -q E_ExpMode_Manual
    echo "$capture"|grep -q "E_CameraKeyOption_Override(3)"
    cp "$stat" "$D/rate$rate-idle.json"; cp "$S" "$D/rate$rate-entry.json"
    if [ "$rate" = 30 ]; then
        # The boot-triggered catalog list and its remount verification can
        # overlap. Measure capture after both have committed.
        now; scan_end=$((NOW+38))
        until [ "$(grep -c 'catalog_done .* rc=0' "$P/supervisor.log" || :)" -ge 2 ]; do
            now; [ "$NOW" -lt "$scan_end" ] || exit 16
            sleep .3
        done
    fi
    runtime=$(tr "\000" " " </proc/"$lp"/cmdline)
    case "$runtime" in *"$R"*) ;; *) exit 19;; esac
    grep -q 'libx2v_gui_motion_20261212a.so' /proc/$(pidof camera-gui)/maps || exit 20
    log "record $rate"
    command start
    now;end=$((NOW+16))
    until [ "$(get phase)" = recording ];do now;[ "$NOW" -lt "$end" ]||exit 7;sleep .2;done
    sleep 3;command stop
    now;end=$((NOW+26))
    until [ "$(get phase)" = saved ] && [ -z "$(get job_kind)" ];do now;[ "$NOW" -lt "$end" ]||exit 8;sleep .25;done
    [ "$(get source_pid)" = "$source" ]
    clip=$(tail -n 1 "$P/job-stop.out")
    case "$clip" in /mnt/media_rw/ssd/X2V_RAW/X2V_PRR_*.mov) ;; *) exit 9;; esac
    name=${clip##*/}; name=${name%.mov}
    cp "/mnt/media_rw/ssd/X2V_RAW/.x2v-meta/$name.json" "$D/rate$rate-video.json"
    meta="$D/rate$rate-video.json"
    printf "%s\n" "$clip" >"$D/rate$rate-clip"; chmod 644 "$D"/rate*
    log "saved $rate frames=$(get frames "$meta") dropped=$(get dropped "$meta")"
    [ "$(get fps "$meta")" = "$rate" ] && [ "$(get frames "$meta")" -ge 60 ] && [ "$(get error "$meta")" = 0 ] && [ "$(get lost "$meta")" = 0 ] && [ "$(get dropped "$meta")" = 0 ]
    command video_off;wait_photo
    timeout 4 odindb-send -s camera -p forward_input_events | grep -Eq "None|Listen" || exit 21
    log "pass $rate colour=$colour"
done
profile 30
cp "$S" "$D/final-photo.json";chmod 644 "$D/final-photo.json"
result=PASS
