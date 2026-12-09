#!/system/bin/sh
set -eu
D=/blackbox/x2v-permanent-20261118r
Q=/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh
R=/blackbox/x2v-shotpreview-20261118r/supervisor_r.sh
STUB=/system/etc/x2v/x2v_video_supervisor_20261118r.sh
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
        profile 25 || :
        stop_gui && launch "$Q" || { write_result Q_RELOAD_FAILED;return; }
    fi
    write_result "$result"
}
cd "$D"
for n in $(seq 1 70);do [ ! -f qa.go ]||break;sleep .2;done
[ -f qa.go ] || exit 3
cg=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$$/cgroup)
tc=$(sed -n 's/^[0-9]*:cpuacct:\(.*\)/\1/p' /proc/$(pidof camera-test)/cgroup)
[ -n "$cg" ] && [ "$cg" != "$tc" ] && photo || exit 4
trap finish EXIT;trap 'exit 5' HUP INT TERM
log "launch $cg"
stop_gui; launched=1; launch "$STUB"
for rate in 24 30; do
    profile "$rate"; log "entry $rate"; command video_on
    now;end=$((NOW+50))
    until ready;do now;[ "$NOW" -lt "$end" ]||exit 6;sleep .3;done
    source=$(get source_pid); [ "$source" -gt 1 ]
    stat=/tmp/x2v-live/status.json
    colour=$(get preview_seen "$stat"); [ "$colour" -ge 3 ]
    capture=$(timeout 5 odindb-send -s camera -p exp_mode,forward_input_events)
    echo "$capture"|grep -q E_ExpMode_Manual
    echo "$capture"|grep -q "E_CameraKeyOption_OverrideHalfPress(2)"
    cp "$stat" "$D/rate$rate-idle.json"; cp "$S" "$D/rate$rate-entry.json"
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
    [ "$(get fps "$meta")" = "$rate" ] && [ "$(get frames "$meta")" -ge 60 ] && [ "$(get error "$meta")" = 0 ] && [ "$(get lost "$meta")" = 0 ] && [ "$(get dropped "$meta")" = 0 ]
    printf "%s\n" "$clip" >"$D/rate$rate-clip"; chmod 644 "$D"/rate*
    command video_off;wait_photo
    log "pass $rate colour=$colour"
done
profile 25
cp "$S" "$D/r-final-photo.json";chmod 644 "$D/r-final-photo.json"
result=PASS
