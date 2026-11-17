#!/system/bin/sh
sh /blackbox/x2v-permanent-20261117q/scripts/stage.sh >/blackbox/x2v-permanent-20261117q/stage-continuation.log 2>&1
r=$?
printf '{"exitcode":%s}\n' "$r" >/blackbox/x2v-permanent-20261117q/stage-continuation-done.json
chmod 644 /blackbox/x2v-permanent-20261117q/stage-continuation*
