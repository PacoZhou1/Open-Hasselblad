#!/system/bin/sh
set -eu
D=@FOLDER@
S=/tmp/x2v-product/state.json
for bit in '"mode":"photo"' '"session":"down"' '"photo_ready":true' '"job_kind":""' '"source_pid":0,' '"usb_hold":false';do grep -Fq "$bit" "$S"; done
grep -q ' /system .* ro,' /proc/mounts
[ "$(ls /system/etc/x2v/x2v_product_boot_*.sh|sort|tail -1)" = /system/etc/x2v/x2v_product_boot_20261214h.sh ]
timeout 3 odindb-send -s storage -p export_storage_to_pc |grep -qx 'export_storage_to_pc = false'
timeout 3 odindb-send -s error -p active_error|grep -qx 'active_error = false'
select_file(){
    f="$D/quality$1.so"
    dst=/system/lib64/libx2v_quality${1}_20261214e2.so
    case "$1" in 24) want=@24@;;25) want=@25@;;*) exit 11;;esac
}
checked(){ printf '%s  %s\n' "$want" "$1"|sha256sum -c - >/dev/null; }
case "$1" in
  install)
    # %a is before reserved ext4 blocks. Budget the exact two files,
    # rounding each allocation up and retaining an extra MiB unreserved.
    set -- $(stat -f -c '%a %S' /system)
    available=$1; unit=$2; needed=0
    [ "$unit" = 4096 ] || exit 10
    for blob in "$D/quality24.so" "$D/quality25.so";do
        bytes=$(stat -c %s "$blob")
        [ "$bytes" -gt 0 ] && [ "$bytes" -le 550000 ] || exit 10
        needed=$((needed+(bytes+unit-1)/unit))
    done
    [ "$available" -gt $((needed+256)) ] || exit 10
    set -- install
    for fps in 24 25;do
        select_file "$fps"
        [ ! -e "$dst" ] && [ ! -e "$dst.pending" ] || exit 8
        checked "$f"
    done;;
  restore)
    for fps in 24 25;do
        select_file "$fps"
        checked "$dst"
        if grep -lF "$dst" /proc/[0-9]*/maps >/dev/null 2>&1;then exit 7;fi
    done;;
  *) exit 9;;
esac
rw=0;complete=0;placed=""
finish(){
    code=$?
    trap - EXIT HUP INT TERM
    if [ "$rw" = 1 ];then
        if [ "$1" = install ] && [ "$complete" = 0 ];then
            for item in $placed;do rm -f "$item" || :;done
        fi
        sync; mount -o remount,ro /system || code=2
    fi
    exit "$code"
}
action=$1
trap 'finish "$action"' EXIT
trap 'exit 9' HUP INT TERM
rw=1
mount -o remount,rw /system
for fps in 24 25;do
    select_file "$fps"
    if [ "$action" = install ]; then
        placed="$placed $dst.pending"
        cp "$f" "$dst.pending"
        chmod 644 "$dst.pending"
        restorecon "$dst.pending"
        checked "$dst.pending"
        placed="$placed $dst"
        mv "$dst.pending" "$dst"
        checked "$dst"
    else
        rm "$dst"
    fi
done
complete=1
echo "rates_$action"
