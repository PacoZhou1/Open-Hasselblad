#!/system/bin/sh
set -u
cd /data/local/tmp/x2v-quiet-test || exit 2
gen=10000000-aaaa-1111-2222-000000000001
for task in request rotate stop owner down stale;do
  rm -f vot-pref-request video-afc.stop
  echo 4242 >service.pid; echo "$gen" >vot-pref-generation;echo up >session
  case "$task" in stale) echo '8 arm true' >vot-pref-request;;esac
  begin=$(date +%s%N)
  ./demo 4242 "$gen" "" & p=$!
  if [ "$task" != stale ];then
    sleep .14
    echo 41 >status.json
    sleep .08
    kill -0 "$p" 2>/dev/null || { wait "$p";echo "early $task rc=$?";exit 4; }
  fi
  change=$(date +%s%N)
  case "$task" in
    request) echo '8 arm true' >req.tmp;mv req.tmp vot-pref-request;;
    rotate) echo other >vot-pref-generation;;
    stop) touch video-afc.stop;;
    owner) echo 4422 >service.pid;;
    down) echo down >session;;
  esac
  wait "$p" || exit 5
  exit_at=$(date +%s%N)
  echo "$task $begin $change $exit_at"
done
