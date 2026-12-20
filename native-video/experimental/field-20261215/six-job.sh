#!/system/bin/sh
# Runs under the photo supervisor. Never reuse a capture ticket or retry a shutter.
set -u
umask 077
owner=$1
action=$2
case "$owner" in ''|*[!a-zA-Z0-9_-]*) exit 30;;esac
dir=@DIR@
merge=@MERGER@
active=$dir/six-active
SSD=/mnt/media_rw/ssd
cd "$dir" || exit 30
export X2V_SIX_OWNER="$owner"
report(){ echo "$owner $1" > /tmp/x2v-product/six.next && mv /tmp/x2v-product/six.next /tmp/x2v-product/six; }
# A worker must see the new state from its own start, never yesterday's photo_ready.
n=0
until grep -Fq '"six_ticket":"'"$owner"'","job_kind":"six"' /tmp/x2v-product/state.json;do
    sleep .1
    n=$((n+1)); [ "$n" -lt 60 ] || exit 30
done
if [ -f "$active" ];then
    read -r prior <"$active" || exit 71
    case "$prior" in ''|*[!a-zA-Z0-9_-]*) exit 71;;esac
    report restore
    if [ -e "$dir/six-$prior/stage" ];then
        sh "$dir/six-session.sh" recover "$dir/six-$prior" || exit 71
    fi
    rm -f "$active" ||exit 71
    # Never replay an interrupted acquisition.
    exit 33
fi
[ "$action" = capture ] || exit 33
p=$dir/six-$owner
[ ! -e "$p" ] || exit 30
[ -x "$merge" ] || exit 30
report setup
# The native menu may park the photo live view. Resume the stock graph only.
snapshot(){ timeout 4 odindb-send -s camera -p live_view_state,stream_group,drive_mode; }
s=$(snapshot) || exit 10
echo "$s"|grep -qx 'drive_mode = E_DriveModes_Single(0)' || exit 11
echo "$s"|grep -qx 'stream_group = E_StreamGroup_Still16bit(0)' || exit 11
if echo "$s"|grep -q 'E_LiveViewState_Off(';then
    timeout 6 odindb-send -s camera -m set_live_view true || exit 11
    sleep .6
fi
echo "$owner" >"$active.next" && mv "$active.next" "$active" && sync || exit 30
report capture
sh "$dir/six-session.sh" capture "$p"
rc=$?
if [ -f "$p/stage" ] && [ "$(cat "$p/stage")" != restored ]; then exit 71;fi
rm -f "$active" || exit 71
[ "$rc" = 0 ] || exit "$rc"
report align
awk -F/ '
  NF!=7 || $0 !~ /^\/mnt\/media_rw\/ssd\/DCIM\/[A-Za-z0-9_]+\/[A-Za-z][0-9]+\.3FR$/ {bad=1}
  NR>1 && (d!=$6 || substr($7,1,1)!=prefix || int(substr($7,2))+0!=last+1){bad=1}
  {d=$6;prefix=substr($7,1,1);last=int(substr($7,2))}
  END{exit bad || NR!=6}' "$p/photos" ||exit 28
set -f
set -- $(cat "$p/photos")
[ "$#" = 6 ] || exit 28
for file;do [ -s "$file" ] || exit 28;done
name=${1##*/}
name=${name%.3FR}
folder=$SSD/X2V_400MP
# Recheck ownership after return to SingleShot; don't create a directory on an unmounted target.
mounted(){
    awk '$2=="/mnt/media_rw/ssd" && $4 ~ /(^|,)rw(,|$)/ {ok=1} END{exit !ok}' /proc/mounts &&
    grep -Fq '"usb_hold":false' /tmp/x2v-product/state.json &&
    [ ! -e /tmp/x2v-product/shutdown-requested ]
}
mounted && mkdir -p "$folder" && [ ! -L "$folder" ] || exit 32
target=$folder/X2V_400MP_$name.dng
[ ! -e "$target" ] || exit 32
printf '%s\n' "$target" >"$p/output"
read -r up other </proc/uptime
echo "$up merge" >>"$p/events"
report merge
timeout 210 "$merge" --merge-rggb "$target" "$@" >"$p/merge.log" 2>&1
rc=$?
read -r up other </proc/uptime
echo "$up result=$rc" >>"$p/events"
if [ "$rc" = 0 ];then
    grep -qx 'PASS 23310x17482 GRBG' "$p/merge.log" &&
    [ "$(stat -c %s "$target")" = 815014936 ] || exit 32
    exit 0
fi
if grep -Eq 'ambiguous, moving|insufficient exposure' "$p/merge.log";then exit 31;fi
exit 32
