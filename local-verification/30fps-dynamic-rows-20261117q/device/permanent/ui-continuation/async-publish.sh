#!/system/bin/sh
sh /blackbox/x2v-permanent-20261117q/scripts/publish.sh >/blackbox/x2v-permanent-20261117q/publish.log 2>&1
r=$?
printf '{"exitcode":%s}\n' "$r" >/blackbox/x2v-permanent-20261117q/publish-done.json
chmod 644 /blackbox/x2v-permanent-20261117q/publish.log /blackbox/x2v-permanent-20261117q/publish-done.json
