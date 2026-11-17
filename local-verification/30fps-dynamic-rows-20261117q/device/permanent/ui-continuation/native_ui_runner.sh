#!/system/bin/sh
# Independent bounded shell runner. No factorycamera-test RPC during ownership handoff.
set -u
CASE=/blackbox/x2v-q-install-ui-20261117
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
 runner_rc=$?;trap - EXIT INT TERM HUP
 log "cleanup result=$result runner_rc=$runner_rc"
 echo home >$GUI;sleep .5;photo_cmd;ok=1;wait_photo || ok=0
 if [ "$ok" = 1 ];then
  echo "$(date +%s%N) profile_raw_3920_2946_25" >$CMD
  now;end=$((NOW+8));while [ "$(val profile_id)" != raw_3920_2946_25 ];do now;[ "$NOW" -lt "$end" ] || { ok=0;break; };sleep .2;done
 fi
 if [ "$result" = FAIL_NATIVE ] && [ "$ok" = 1 ];then
  terminate_gui_task && launch "$BOOT" || ok=0
  [ "$ok" = 1 ] && sh /blackbox/x2v-permanent-20261117q/scripts/rollback.sh restore >$CASE/rollback-result.txt 2>&1 || ok=0
 fi
 gui_snap final;cp "$STATE" $CASE/final-state.json
 grep ' /system ' /proc/mounts >$CASE/final-mount.txt
 printf '{"result":"%s","cleanup_ok":%s,"runner_exit":%s}\n' "$result" "$ok" "$runner_rc" >$CASE/done.json
 chmod 644 $CASE/* 2>/dev/null || true
}
trap cleanup EXIT
trap 'exit 7' INT TERM HUP
result=FAIL_NATIVE
now;end=$((NOW+20));while [ ! -f "$CASE/handoff.go" ];do now;[ "$NOW" -lt "$end" ] || exit 8;sleep .05;done
owned_down || exit 9
terminate_gui_task || exit 10
launch "$K" || exit 11
gui_snap q-photo
# This continuation records no take and uses the existing most-recent30fps clip.
echo "$(date +%s%N) profile_raw_3920_2946_30" >$CMD
now;end=$((NOW+8));while [ "$(val profile_id)" != raw_3920_2946_30 ];do now;[ "$NOW" -lt "$end" ] || exit 12;sleep .2;done
echo video >$GUI;now;end=$((NOW+55))
while true;do
 [ "$(val phase)" != error ] || { copylogs firstfail;exit 14; }
 if [ "$(val mode)" = video ] && [ "$(val session)" = up ] && [ "$(val backend_ready)" = true ] && [ -z "$(val job_kind)" ];then break;fi
 now;[ "$NOW" -lt "$end" ] || { copylogs firstfail;exit 17; };sleep 1
done
p=$(val source_pid);kill -0 "$p" || exit 18
cat /proc/$p/maps >$CASE/owned-maps.txt
result=FAIL_UI
/system/bin/inject-keypress -k Play -t 100 >$CASE/key-play.txt 2>&1;kr=$?;echo "rc=$kr" >>$CASE/key-play.txt
[ "$kr" = 0 ] && ! grep -q 'Invalid key' $CASE/key-play.txt || exit 40
now;end=$((NOW+8));while true;do gui_snap gallery;[ "$(val gallery $CASE/gallery-GUI.json)" = true ] && break;now;[ "$NOW" -lt "$end" ] || exit 41;done
/system/bin/inject-keypress -k Enter -t 100 >$CASE/key-enter-open.txt 2>&1;kr=$?;echo "rc=$kr" >>$CASE/key-enter-open.txt
[ "$kr" = 0 ] && ! grep -q 'Invalid key' $CASE/key-enter-open.txt || exit 42
# Enter input gets a bounded UI condition check. A separate mailbox fallback is explicitly labelled.
now;end=$((NOW+4));opened=0
while true;do gui_snap enter-open;case "$(val playbackPhase $CASE/enter-open-GUI.json)" in playing|loading) opened=1;break;;error) break;;esac;now;[ "$NOW" -lt "$end" ] || break;done
if [ "$opened" = 0 ];then echo play >$GUI;echo mailbox_play_controller_open >$CASE/open-route.txt;else echo official_Enter_key >$CASE/open-route.txt;fi
now;end=$((NOW+18))
while true;do
 gui_snap playing
 [ "$(val playbackPhase $CASE/playing-GUI.json)" = playing ] && break
 [ "$(val playbackPhase $CASE/playing-GUI.json)" != error ] || exit 43
 now;[ "$NOW" -lt "$end" ] || exit 44
done
printf '{"source_pid":%s,"phase":"playing"}\n' "$p" >$CASE/playing-ready.json;chmod 644 $CASE/playing-ready.json
echo shot$(date +%s%N) >$GUI;sleep .6;cp /blackbox/x2v-native-20261011/prr-gui-cmd.bmp $CASE/playing.bmp
now;end=$((NOW+10));while [ ! -f $CASE/progress.done ];do now;[ "$NOW" -lt "$end" ] || exit 45;sleep .1;done
# Optional supported Enter pause, followed by normal home return regardless of this optional key behavior.
/system/bin/inject-keypress -k Enter -t 100 >$CASE/key-enter-pause.txt 2>&1;kr=$?;echo "rc=$kr" >>$CASE/key-enter-pause.txt
[ "$kr" = 0 ] && ! grep -q 'Invalid key' $CASE/key-enter-pause.txt || exit 46
gui_snap pause-observed
echo home >$GUI
now;end=$((NOW+8));while true;do gui_snap playback-return;[ "$(val gallery $CASE/playback-return-GUI.json)" = false ] && [ "$(val playing $CASE/playback-return-GUI.json)" = false ] && break;now;[ "$NOW" -lt "$end" ] || exit 47;done
result=FAIL_NATIVE
photo_cmd;wait_photo || exit 48
gui_snap photo-before-menu
result=FAIL_UI
/system/bin/inject-keypress -k Menu -t 100 >$CASE/key-menu.txt 2>&1;kr=$?;echo "rc=$kr" >>$CASE/key-menu.txt
[ "$kr" = 0 ] && ! grep -q 'Invalid key' $CASE/key-menu.txt || exit 49
now;end=$((NOW+8));while true;do gui_snap photo-menu;[ "$(val stock $CASE/photo-menu-GUI.json)" != "$(val stock $CASE/photo-before-menu-GUI.json)" ] && break;now;[ "$NOW" -lt "$end" ] || exit 50;done
echo shot$(date +%s%N) >$GUI;sleep .6;cp /blackbox/x2v-native-20261011/prr-gui-cmd.bmp $CASE/photo-menu.bmp
/system/bin/inject-keypress -k Escape -t 100 >$CASE/key-escape.txt 2>&1;kr=$?;echo "rc=$kr" >>$CASE/key-escape.txt
[ "$kr" = 0 ] && ! grep -q 'Invalid key' $CASE/key-escape.txt || exit 51
gui_snap photo-menu-return
owned_down || { result=FAIL_NATIVE;exit 52; }
result=PASS
log core_UI_complete
exit 0
