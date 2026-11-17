#!/system/bin/sh
set -u
PATH=${X2V_PREF_PATH:-/sbin:/system/sbin:/system/bin:/system/xbin}
export PATH
LIVE=${X2V_AF_LIVE:-/tmp/x2v-live}
PREF_LEDGER=${X2V_PREF_LEDGER:-/blackbox/x2v-native-20261011/video/vot-arbitrary-preference}
. "${X2V_PREF_HELPER:-/system/etc/x2v/x2v_vot_preference_20261113b.sh}"
X2V_PREF_DAEMON=1
export X2V_PREF_DAEMON
pref_log() { echo "PREF $*"; }
owner=$1;last=
read_file() { FILE_TEXT=;IFS= read -r FILE_TEXT 2>/dev/null < "$1" || true; }
cleanup() { read_file "$LIVE/vot-pref.pid";[ "$FILE_TEXT" != "$$" ] || rm -f "$LIVE/vot-pref.pid"; }
trap cleanup EXIT
trap 'exit 0' HUP INT TERM
[ -n "${X2V_PREF_GENERATION:-}" ] || exit 1
while kill -0 "$owner" 2>/dev/null && [ ! -e "$LIVE/video-afc.stop" ]; do
    read_file "$LIVE/vot-pref-generation";[ "$FILE_TEXT" = "$X2V_PREF_GENERATION" ] || break
    read_file "$LIVE/service.pid";[ "$FILE_TEXT" = "$owner" ] || break
    read_file "$LIVE/session";[ "$FILE_TEXT" = up ] || break
    seq= action= value= extra=
    read seq action value extra 2>/dev/null < "$LIVE/vot-pref-request" || true
    case "$seq" in ''|*[!0-9-]*) sleep .1;continue;; esac
    if [ -z "$extra" ] && [ "$seq" != "$last" ] && pref_commit_request "$action" "$value"; then
        printf '%s\n' "$seq" > "$LIVE/vot-pref-ack.tmp" && mv "$LIVE/vot-pref-ack.tmp" "$LIVE/vot-pref-ack"
        last=$seq
    fi
    sleep .1
done
