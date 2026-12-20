#!/system/bin/sh
# X2D II / 1.3.16.2. Photo session only. One high-level native request.
# Do not move an actuator, select a drive, delete a photo, or retry a capture.
set -u
umask 077
action=$1
job=$2
case "$job" in /blackbox/x2v-*/six-*) ;; *) exit 8;; esac
case "$job" in *..*|*[!a-zA-Z0-9_./-]*) exit 8;; esac
case "$action" in capture) mkdir "$job" || exit 9;; recover) ;; *) exit 8;; esac
cd "$job" || exit 9
L=/tmp/x2v-live
D=/mnt/media_rw/ssd/DCIM
S=/tmp/x2v-product/state.json
log(){ read t x </proc/uptime; printf '%s %s\n' "$t" "$*" >>events; }
get(){ timeout 4 odindb-send -s camera -p "$1"; }
read1(){ val=$(get "$1") || return 1; case "$val" in "$1 = "*) printf '%s' "${val#* = }";; *) return 1;;esac; }
same(){ [ "$(read1 "$1")" = "$2" ]; }
put(){
    timeout 4 odindb-send -s camera -p "$1" -- "$2" || return 1
    same "$1" "$3"
}
idle(){
    local x
    x=$(get do_exposure_active,exposures_processing_counter,exposure_status) || return 1
    echo "$x"|grep -qx 'do_exposure_active = false' &&
    echo "$x"|grep -qx 'exposures_processing_counter = 0' &&
    echo "$x"|grep -qx 'exposure_status = E_ExposureStatus_None(0)'
}
drain(){
    local i=0
    while [ "$i" -lt 120 ];do
        idle && return 0
        sleep .5; i=$((i+1))
    done
    return 1
}
photo(){
    local x
    [ ! -f "$L/service.pid" ] && [ ! -f /tmp/x2v-product/shutdown-requested ] &&
    [ "$(getprop init.svc.camera-service)" = running ] || return 1
    x=$(cat "$S")||return 1
    for k in '"mode":"photo"' '"session":"down"' '"source_pid":0,' '"usb_hold":false';do
        echo "$x"|grep -Fq "$k"||return 1
    done
    case "$x" in
        *'"job_kind":"six"'*)
            [ -n "${X2V_SIX_OWNER:-}" ] && echo "$x"|grep -Fq '"six_ticket":"'"$X2V_SIX_OWNER"'"';;
        *'"job_kind":""'*)
            [ -z "${X2V_SIX_OWNER:-}" ] && echo "$x"|grep -Fq '"photo_ready":true';;
        *)return 1;;
    esac
}
healthy(){
    local x
    x=$(timeout 4 odindb-send -s system -p system_state,battery_status,temperature_status) || return 1
    echo "$x"|grep -qx 'system_state = E_SystemState_Active(1)' &&
    echo "$x"|grep -qx 'battery_status = E_BatteryStatus_Normal(0)' &&
    echo "$x"|grep -Eq 'temperature_status = E_TemperatureStatus_(Low|Moderate)' &&
    timeout 3 odindb-send -s error -p active_error |grep -qx 'active_error = false'
}

store_ready(){
    local s
    s=$(timeout 4 odindb-send -s storage -p export_storage_to_pc,ptp_mode_enabled,storage_processing_counter,format_active,remove_active,capture_storage_mode,internal_flash_status,external_card_status)||return 1
    for field in export_storage_to_pc ptp_mode_enabled format_active remove_active;do
        echo "$s"|grep -qx "$field = false" || return 1
    done
    echo "$s"|grep -qx 'storage_processing_counter = 0' &&
    echo "$s"|grep -qx 'internal_flash_status = E_MediaStatus_Active(0)' &&
    echo "$s"|grep -qx 'external_card_status = E_MediaStatus_Absent(2)' &&
    echo "$s"|grep -qx 'capture_storage_mode = E_CaptureStorageMode_LocalStorage(1)' ||return 1
    local unit free
    unit=$(stat -f -c %S /mnt/media_rw/ssd) && free=$(stat -f -c %a /mnt/media_rw/ssd) &&
        [ "$unit" -ge 1024 ] && [ "$free" -gt "$((4194304/(unit/1024)))" ]
}
journal(){
    printf '%s\n' "$1" >stage.next && mv stage.next stage && sync
}
restore(){
    [ -f stage ] || return 0
    [ "$(cat stage)" != restored ] || return 0
    log restore
    drain && photo || return 1
    local a
    a=$(read1 multishot_control_mode) || return 1
    case "$a" in
        'E_MultiShotMode_Auto6(2)') put multishot_control_mode E_MultiShotMode_SingleShot 'E_MultiShotMode_SingleShot(0)' || return 1;;
        'E_MultiShotMode_SingleShot(0)') ;;
        *) return 1;;
    esac
    local f
    f=$(cat format)||return 1
    case "$f" in
        'E_ImageFormat_Raw(0)') fmt=E_ImageFormat_Raw;;
        'E_ImageFormat_RawJpeg(1)') fmt=E_ImageFormat_RawJpeg;;
        'E_ImageFormat_Jpeg(2)') fmt=E_ImageFormat_Jpeg;;
        'E_ImageFormat_RawHeif(3)') fmt=E_ImageFormat_RawHeif;;
        'E_ImageFormat_Heif(4)') fmt=E_ImageFormat_Heif;;
        *) return 1;;
    esac
    if ! same image_format "$f"; then
        same image_format 'E_ImageFormat_Raw(0)' && put image_format "$fmt" "$f" || return 1
    fi

    for key in ael_user ael_reset_after_exposure;do
        a=$(cat "$key")||return 1
        case "$a" in true|false) ;; *)return 1;;esac
        same "$key" "$a" || put "$key" "$a" "$a" || return 1
    done
    same drive_mode 'E_DriveModes_Single(0)' &&
    same multishot_control_mode 'E_MultiShotMode_SingleShot(0)' &&
    same image_format "$f" &&
    same ael_user "$(cat ael_user)" &&
    same ael_reset_after_exposure "$(cat ael_reset_after_exposure)" ||return 1
    journal restored || return 1
    log restored
}
finish(){
    rc=$?
    trap - EXIT HUP INT TERM
    restore || { log recovery_required;exit 71; }
    exit "$rc"
}
if [ "$action" = recover ];then restore;exit $?;fi
listing(){
    find "$D" -maxdepth 2 -type f -name '*.3FR' >"$1.raw" ||return 1
    LC_ALL=C sort "$1.raw" >"$1"
}
log begin
photo && healthy && store_ready && idle || exit 10
same drive_mode 'E_DriveModes_Single(0)' &&
same multishot_control_mode 'E_MultiShotMode_SingleShot(0)' &&
same live_view_state 'E_LiveViewState_Active(1)' &&
same stream_group 'E_StreamGroup_Still16bit(0)' ||exit 11
get exp_mode,tv_selected,av_selected,sv_selected >selected ||exit 12
for key in ael_user ael_reset_after_exposure image_format;do
    val=$(read1 "$key")||exit 13
    case "$key" in
        image_format) echo "$val" >format || exit 13;;
        *) case "$val" in true|false) echo "$val" >"$key"||exit 13;; *)exit 13;; esac;;
    esac
done
listing before ||exit 14
trap finish EXIT
trap 'exit 72' HUP INT TERM
journal prepared || exit 15
log prepared
put multishot_control_mode E_MultiShotMode_Auto6 'E_MultiShotMode_Auto6(2)' || exit 16
same image_format 'E_ImageFormat_Raw(0)' || put image_format E_ImageFormat_Raw 'E_ImageFormat_Raw(0)' || exit 17
same ael_reset_after_exposure false || put ael_reset_after_exposure false false || exit 18
same ael_user true || put ael_user true true || exit 19
same ae_lock_enabled true || exit 20

get exp_mode,tv_selected,av_selected,sv_selected >locked && cmp locked selected || exit 21
photo && healthy && idle && store_ready &&
same drive_mode 'E_DriveModes_Single(0)' &&
same multishot_control_mode 'E_MultiShotMode_Auto6(2)' &&
same image_format 'E_ImageFormat_Raw(0)' && same ael_user true ||exit 22
journal requested ||exit 23
log request
timeout 45 odindb-send -s camera -m do_exposure_extended2 true 'E_SessionOptions_SimpleDriveMode|E_SessionOptions_SkipAutoFocus|E_SessionOptions_MultiShotExposure' 30000 >reply 2>&1
ack=$?
log "complete rc=$ack"
drain || exit 24
n=$(read1 exposures_in_multishot_session)||exit 25
echo "$n" >count
log "frames=$n"
restore ||exit 71
[ "$ack" = 0 ] && [ "$n" = 6 ] ||exit 26
listing after ||exit 27
awk 'FILENAME==ARGV[1]{old[$0]=1;next} !($0 in old)' before after >photos
[ "$(wc -l <photos)" -eq 6 ]||exit 28
log complete
