#!/system/bin/sh
# Independent bounded shell runner. No factorycamera-test RPC during ownership handoff.
set -u
CASE=/blackbox/x2v-q-install-verification-20261117
STATE=/tmp/x2v-product/state.json
CMD=/tmp/x2v-product/gui.cmd
GUI=/blackbox/x2v-native-20261011/gui-cmd
BOOT=/system/etc/x2v/x2v_video_supervisor_20261117b.sh
K=/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh
switched=0
result=FAIL
record_requested=0
cleanup_ok=0
now() { read up rest </proc/uptime; NOW=${up%%.*}; }
log() { read up rest </proc/uptime; printf '%s %s\n' "$up" "$*" >>$CASE/runner-events.log; }
val() {
 x2v_val_line=""
 IFS= read -r x2v_val_line <"${2:-$STATE}" || :
 case "$x2v_val_line" in *\"$1\":*) ;; *) return 0;;esac
 x2v_val_text=${x2v_val_line#*\"$1\":}
 x2v_val_text=${x2v_val_text%%,*}
 x2v_val_text=${x2v_val_text%%\}*}
 x2v_val_out=""
 while [ -n "$x2v_val_text" ];do
  x2v_val_ch=${x2v_val_text%"${x2v_val_text#?}"}
  x2v_val_text=${x2v_val_text#?}
  case "$x2v_val_ch" in '"'|[[:space:]]) ;; *) x2v_val_out=$x2v_val_out$x2v_val_ch;;esac
 done
 printf '%s' "$x2v_val_out"
}
snap() { cp "$STATE" $CASE/state.pending && chmod 644 $CASE/state.pending && mv $CASE/state.pending $CASE/state.json; }
owned_down() { [ "$(val mode)" = photo ] && [ "$(val photo_ready)" = true ] && [ "$(val session)" = down ] && [ "$(val source_pid)" = 0 ] && [ -z "$(val job_kind)" ]; }
wait_photo() { now; end=$((NOW+55)); while ! owned_down;do snap;now;[ "$NOW" -lt "$end" ] || return 1;sleep 1;done;snap; }
copylogs() { for n in service.log service.log.1 session.log session.log.1;do head -c 500000 /blackbox/x2v-native-20261011/video/$n >$CASE/$1-$n 2>/dev/null || true;chmod 644 $CASE/$1-$n;done; }
terminate_gui_task() {
 owned_down || return 1
 p=$(val supervisor_pid);tr '\000' ' ' </proc/$p/cmdline >$CASE/task-before-term.txt
 grep -q -E 'supervisor_q.sh|x2v_video_supervisor_20261117b.sh' $CASE/task-before-term.txt || return 1
 ids="$p $(pidof camera-gui 2>/dev/null)";kill -TERM $ids 2>/dev/null || true
 now;end=$((NOW+12))
 while [ -n "$(awk '$3 != "Z" {print $1}' $(for i in $ids;do echo /proc/$i/stat;done) 2>/dev/null)" ];do now;[ "$NOW" -lt "$end" ] || return 1;sleep .2;done
}
launch() { toybox nohup setsid sh "$1" >>$CASE/runtime-launch.log 2>&1 & launched=$!;now;end=$((NOW+40));while true;do snap;if [ "$(val supervisor_pid)" = "$launched" ] && [ "$(val gui_ready)" = true ] && owned_down;then return 0;fi;now;[ "$NOW" -lt "$end" ] || return 1;sleep .3;done; }
photo_cmd() { echo photo >$GUI; }
gui_snap() {
 echo diagsnapshot$(date +%s%N) >$GUI
 sleep .6
 cp /tmp/x2v-product/gui-state.json "$CASE/$1-GUI.json"
 chmod 644 "$CASE/$1-GUI.json"
}
cleanup() {
 runner_rc=$?
 log "cleanup result=$result runner_rc=$runner_rc"
 trap - EXIT INT TERM HUP
 ok=1
 echo home >$GUI;sleep .5
 photo_cmd;wait_photo || ok=0
 if [ "$ok" = 1 ];then
  echo "$(date +%s%N) profile_raw_3920_2946_25" >$CMD
  now;end=$((NOW+8));while [ "$(val profile_id)" != raw_3920_2946_25 ];do now;[ "$NOW" -lt "$end" ] || { ok=0;break; };sleep .2;done
 fi
 if [ "$result" != PASS ] && [ "$ok" = 1 ];then
  terminate_gui_task && launch "$BOOT" || ok=0
  if [ "$ok" = 1 ];then sh /blackbox/x2v-permanent-20261117q/scripts/rollback.sh restore >$CASE/rollback-result.txt 2>&1 || ok=0;fi
 fi
 gui_snap final
 cp "$STATE" $CASE/final-state.json
 grep ' /system ' /proc/mounts >$CASE/final-mount.txt
 printf '{"result":"%s","cleanup_ok":%s,"handoff_factory_requests":0}\n' "$result" "$ok" >$CASE/done.json
 chmod 644 $CASE/* 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 7' INT TERM HUP
now;end=$((NOW+20));while [ ! -f "$CASE/handoff.go" ];do now;[ "$NOW" -lt "$end" ] || exit 8;sleep .05;done
log gate_open
owned_down || exit 9
switched=1
terminate_gui_task || exit 10
launch "$K" || exit 11
gui_snap q-photo
for rate in 24 25 30;do
 log "rate_begin $rate"
 echo "$(date +%s%N) profile_raw_3920_2946_$rate" >$CMD
 now;end=$((NOW+8));while [ "$(val profile_id)" != raw_3920_2946_$rate ];do now;[ "$NOW" -lt "$end" ] || exit 12;sleep .2;done
 echo video >$GUI
 now;end=$((NOW+55));p=0
 while true;do
  [ "$(val phase)" != error ] || { copylogs rate$rate-firstfail;exit 14; }
  case "$(val temperature_status)" in high|critical) exit 15;;esac
  if [ "$(val mode)" = video ] && [ "$(val session)" = up ] && [ "$(val backend_ready)" = true ] && [ -z "$(val job_kind)" ];then break;fi
  now;[ "$NOW" -lt "$end" ] || { copylogs rate$rate-firstfail;exit 17; };sleep 1
 done
 p=$(val source_pid);kill -0 "$p" || exit 18
 cat /proc/$p/maps >$CASE/rate$rate-maps.txt
 cp "$STATE" $CASE/rate$rate-before-state.json
 cp /tmp/x2v-live/exposure-raw.json $CASE/rate$rate-before-raw.json
 gui_snap rate$rate-before
 echo record >$GUI;log "record_requested rate=$rate pid=$p"
 now;end=$((NOW+24))
 while true;do
  kill -0 "$p" || exit 23
  line="";IFS= read -r line </tmp/x2v-live/status.json || true
  case "$line" in *'"error":0,'*) ;; *) exit 24;;esac
  case "$line" in *'"state":"recording"'*) break;;esac
  now;[ "$NOW" -lt "$end" ] || exit 26;sleep .1
 done
 sleep 3
 echo stoprec >$GUI;log "stop_requested rate=$rate"
 now;end=$((NOW+35))
 while true;do
  kill -0 "$p" || exit 27
  line="";IFS= read -r line </tmp/x2v-live/status.json || true
  case "$line" in *'"error":0,'*) ;; *) exit 28;;esac
  case "$line" in *'"state":"idle"'*) break;;esac
  now;[ "$NOW" -lt "$end" ] || exit 29;sleep .1
 done
 now;end=$((NOW+12))
 while true;do
  [ "$(val phase)" != error ] || exit 28
  [ "$(val phase)" = saved ] && [ -z "$(val job_kind)" ] && break
  now;[ "$NOW" -lt "$end" ] || exit 29;sleep .1
 done
 clip=$(tail -n 1 /blackbox/x2v-native-20261011/product/job-stop.out)
 case "$clip" in /mnt/media_rw/ssd/X2V_RAW/*.mov) ;; *) exit 30;;esac
 printf '%s\n' "$clip" >$CASE/rate$rate-clip-path.txt
 stem=${clip##*/};stem=${stem%.mov};folder=${clip%/*}
 cp "$folder/.x2v-meta/$stem.json" $CASE/rate$rate-video.json
 cp /tmp/x2v-live/frame-timing.json $CASE/rate$rate-frame-timing.json
 cp /tmp/x2v-live/exposure-raw.json $CASE/rate$rate-after-raw.json
 cp /tmp/x2v-live/status.json $CASE/rate$rate-status.json
 cp "$STATE" $CASE/rate$rate-after-state.json
 gui_snap rate$rate-after
 copylogs rate$rate
 if [ "$rate" = 30 ];then
  /system/bin/inject-keypress -k Play -t 100
  sleep 1;gui_snap gallery
  [ "$(val gallery $CASE/gallery-GUI.json)" = true ] || exit 41
  /system/bin/inject-keypress -k Select -t 100
  sleep 1;gui_snap playing
  [ "$(val playbackPhase $CASE/playing-GUI.json)" = playing ] || exit 42
  /system/bin/inject-keypress -k Select -t 100
  sleep .3;gui_snap paused
  [ "$(val playbackPhase $CASE/paused-GUI.json)" = paused ] || exit 43
  echo shot$(date +%s%N) >$GUI;sleep .6
  cp /blackbox/x2v-native-20261011/prr-gui-cmd.bmp $CASE/paused.bmp
  echo home >$GUI;sleep .6;gui_snap playback-return
 fi
 photo_cmd;wait_photo || exit 44
 gui_snap rate$rate-photo
 [ "$(val modeSwitchActive $CASE/rate$rate-photo-GUI.json)" = false ] || exit 45
 log "rate_complete $rate"
done
/system/bin/inject-keypress -k Menu -t 100
sleep .6;gui_snap photo-menu
echo shot$(date +%s%N) >$GUI;sleep .6
cp /blackbox/x2v-native-20261011/prr-gui-cmd.bmp $CASE/photo-menu.bmp
/system/bin/inject-keypress -k Escape -t 100
sleep .6;gui_snap photo-menu-return
owned_down || exit 46
result=PASS
log all_checks_complete
exit 0
