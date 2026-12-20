#!/system/bin/sh
# Load the candidate into the temporary GUI only, then restore A7 on disk.
set -eu
T=$1
case "$T" in /blackbox/x2v-vot19/try[0-9]) ;; *) exit 1;; esac
cd "$T"
G=/blackbox/x2v-native-20261011/gui-startup-20261217a7
A=/blackbox/x2v-shutter-20261217a7
state=/tmp/x2v-product/state.json
safe(){
    s=$(cat "$state")
    for key in '"mode":"photo"' '"session":"down"' '"photo_ready":true' '"usb_hold":false' '"job_kind":""' '"source_pid":0,' '"fresh":true';do
        echo "$s" |grep -Fq "$key" ||return 1
    done
    [ "$(cat "$A/boot-approved")" = "$A" ] &&
        timeout 3 odindb-send -s error -p active_error | grep -qx 'active_error = false' &&
        timeout 3 odindb-send -s storage -p export_storage_to_pc |grep -qx 'export_storage_to_pc = false' &&
        timeout 3 odindb-send -s camera -p do_exposure_active |grep -qx 'do_exposure_active = false'
}
restart(){
    old=$(pidof camera-gui)
    case "$old" in ''|*[!0-9]*|0|1) exit 7;; esac
    grep -Fq libx2v_gui_motion_20261217a7.so /proc/"$old"/maps
    safe
    kill -TERM "$old"
    for n in $(seq 1 80);do
        gui=$(pidof camera-gui || :)
        if [ -n "$gui" ] && [ "$gui" != "$old" ] && grep -Fq '"gui_ready":true' "$state";then
            sleep 1
            [ "$gui" = "$(pidof camera-gui)" ] ||return 3
            echo "READY $old $gui"
            return 0
        fi
        sleep .2
    done
    return 8
}
safe
case "$2" in
trial)
    ! grep -Fq " $G " /proc/mounts || exit 12
    sha256sum -c "$A/runtime.sha" >/dev/null
    files="main.qml X2VLiveViewImage.qml VideoTouchTracking.qml TouchTrackingController.js"
    mkdir saved
    for f in $files;do
        [ -f "$G/$f" ] && [ ! -L "$G/$f" ] || exit 13
        ln "$G/$f" "saved/$f"
        cp "$f" "$f.next"
        chmod 644 "$f.next"
    done
    clean(){
        for f in $files;do
            if [ -e "saved/$f" ] && ! [ "saved/$f" -ef "$G/$f" ];then
                mv -f "saved/$f" "$G/$f" ||return 1
            fi
        done
        sha256sum -c "$A/runtime.sha" >/dev/null
    }
    trap 'clean || exit 14' EXIT
    trap 'exit 9' HUP INT TERM
    for f in $files;do mv -f "$f.next" "$G/$f";done
    sha256sum -c next.sha >/dev/null
    restart
    sleep 1
    clean
    trap - EXIT HUP INT TERM
    echo 'A7 files restored';;
restore)
    sha256sum -c "$A/runtime.sha" >/dev/null
    restart
    echo 'original visible';;
*) exit 10;;
esac
