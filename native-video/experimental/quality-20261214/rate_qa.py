"""Add rate and NR evidence gates to the known 13-series in-camera QA transaction."""
from pathlib import Path
import hashlib
ROOT=Path(__file__).resolve().parents[3]
def one(s,old,new):
    assert s.count(old)==1,old
    return s.replace(old,new,1)
def script():
    local=ROOT/'local-verification'
    qa=(local/'shutter-20261213/qa_rates.sh').read_text()
    temp=(local/'oem-dark-13b-20261213/v2/run.sh').read_text()
    pieces=temp[temp.index('exposure() {'):temp.index('stop_gui() {')]
    # Match exactly the exposure-mode enum, not a substring from another field.
    pieces=one(pieces,'exposure |grep -Fq "($1)"','exposure |grep "^exp_mode =" |grep -Fq "($1)"')
    qa=qa.replace('20261213a','20261214a').replace('20261212b','20261214a')
    qa=one(qa,'cd "$D"','GUI_CMD=/blackbox/x2v-native-20261011/gui-cmd\n'+pieces+'''
cd "$D"
test "x$1" = xphoto
[ ! -e qa-done ] || exit 92
[ "$(cat runtime-test)" = READY ]
sha256sum -c runtime.sha >/dev/null
[ "$(ls -1 /system/etc/x2v/x2v_product_boot_*.sh|sort|tail -1)" = /system/etc/x2v/x2v_product_boot_20261213b.sh ]
grep -Fq /system/lib64/libx2v_gui_motion_20261214a.so /proc/$(pidof camera-gui)/maps
test "$(readlink /proc/$(pidof x2v_prr_play_20261214a)/exe)" = /system/bin/x2v_prr_play_20261214a
unit=$(stat -f -c %S /mnt/media_rw/ssd)
free=$(stat -f -c %a /mnt/media_rw/ssd)
# Android mksh uses signed 32-bit arithmetic. Compare KiB-sized block
# counts, keeping the strict 48 GiB headroom without multiplying to bytes.
[ "$unit" -ge 1024 ] && [ "$((unit%1024))" = 0 ] &&
    [ "$free" -gt "$((50331648/(unit/1024)))" ] || exit 52
exposure > before.exp
grep -q "AperturePriority(1)" before.exp
grep -qx "sv_selected = 32766" before.exp
old_tv=76
tweaked=0''')
    qa=qa[:qa.index('for i in $(seq 1 100);')] + qa[qa.index('write_result RUNNING'):]
    qa=one(qa,'    write_result "$result"', '''    if [ "$tweaked" = 1 ] && photo;then
        if exposure|grep -Fq "Manual(0)";then
            timeout 4 odindb-send -s camera -p tv_selected -- "$old_tv" >/dev/null
            timeout 4 odindb-send -s camera -p sv_selected -- 32766 >/dev/null
            setmode 1 || exit 36
        fi
        exposure > after.exp
        grep -q "AperturePriority(1)" after.exp && grep -qx "sv_selected = 32766" after.exp || exit 37
    fi
    write_result "$result"''')
    qa=one(qa,'for rate in 30 25 24;do','''timeout 4 odindb-send -s error -p active_error |grep -qx 'active_error = false'
timeout 4 odindb-send -s storage -p export_storage_to_pc |grep -qx 'export_storage_to_pc = false'
timeout 4 odindb-send -s system -p temperature_status |grep -Eq 'E_TemperatureStatus_(Low|Moderate)'
timeout 4 odindb-send -s camera -p drive_mode |grep -Fq 'E_DriveModes_Single(0)'
tr '\\000' ' ' </proc/"$lp"/cmdline | grep -Fq "$D/supervisor.sh"
tweaked=1
setmode 0
exposure > manual.exp
original=$(sed -n 's/^tv_selected = \\([0-9]*\\)$/\\1/p' manual.exp)
[ -n "$original" ] || exit 90
old_tv=$original
timeout 4 odindb-send -s camera -p tv_selected -- 60 >/dev/null
timeout 4 odindb-send -s camera -p sv_selected -- 108 >/dev/null
for rate in 30 25 24;do''')
    qa=one(qa,'    command start','''    [ "$(cat /tmp/x2v-live/fps)" = "$rate" ] || exit 93
    [ "$(get profile_id)" = "raw_3920_2946_$rate" ] || exit 94
    exposure > "rate$rate-exp"
    grep -qx 'sv_selected = 108' "rate$rate-exp"
    grep -qx 'tv_selected = 60' "rate$rate-exp"
    command start''')
    qa=one(qa,'    sleep 3;command stop','    sleep 4; [ "$(get phase)" = recording ] && command stop')
    # Only the D30 binary emits this extra trace; ignore leftover traces after a profile change.
    qa=one(qa,'if [ -s /tmp/x2v-live/frame-evidence.jsonl ];then',
           'if [ "$rate" = 30 ];then')
    qa=one(qa,'cp "$S" "$D/final-photo.json"', '''[ "$(get profile_id)" = raw_3920_2946_30 ]
photo
cp "$S" "$D/final-photo.json"''')
    qa=one(qa,'    command video_off;wait_photo','''    grep 'X2V_QUALITY ' /blackbox/x2v-native-20261011/video/service.log >"$D/rate$rate-quality"
    frames=$(get frames "$meta")
    grep -Eq "clock samples=$frames .* breaks=0 reversals=0" "$D/rate$rate-quality"
    grep -Fq "seen=$frames active=$frames bypass=0 missing=0" "$D/rate$rate-quality"
    cp "$stat" "$D/rate$rate-saved.json"
    command video_off;wait_photo''')
    return qa
if __name__=='__main__':print(script(),end='')
