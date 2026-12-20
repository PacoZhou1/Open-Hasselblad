# META and root are fixed-cost listings. Only legacy directories need separate
# existence checks; never probe the three sidepaths per flat clip from mksh.
flat_id() {
    flat_mount=
    while read -r id parent device root point other; do
        if [ "$point" = /mnt/media_rw/ssd ]; then
            [ -z "$flat_mount" ] || return 1
            flat_mount="$id:$device"
        fi
    done </proc/self/mountinfo
    [ -n "$flat_mount" ]
}
mixed_root_ok() {
    [ -d "$CLIPS" ] && [ ! -L "$CLIPS" ] && [ ! -L "$CLIPS/.x2v-meta" ]
}
# Called by the owner after wait. Avoid a long shell read loop here.
mixed_commit_ok() {
    mixed_root_ok && [ -s "$CAT_STAGE" ] &&
        IFS= read -r scanned < "$CAT_RECEIPT" && [ -n "$scanned" ] &&
        LC_ALL=C awk -v wanted="$scanned" '
        $5=="/mnt/media_rw/ssd" { n++; id=$1 ":" $3 }
        END { if (n!=1 || id!=wanted) exit 1 }
        ' </proc/self/mountinfo
}
mixed_legacy() {
    while IFS= read -r item;do
        case "$item" in
            X2V_PRR_?*/) kind=clip.mov;;
            X2V_H264_?*/) kind=clip.mp4;;
            X2V_DNG_?*/) kind=proxy.mp4;;
            *) continue;;
        esac
        item=${item%/}
        case "$item" in *[!A-Za-z0-9_-]*) continue;; esac
        old_dir=$CLIPS/$item
        [ ! -L "$old_dir" ] && [ -d "$old_dir" ] && [ -r "$old_dir" ] || return 75
        [ ! -L "$old_dir/clip.json" ] && [ ! -L "$old_dir/$kind" ] || continue
        [ -f "$old_dir/clip.json" ] && [ -f "$old_dir/$kind" ] || continue
        has_thumb=0
        if [ -f "$old_dir/thumb.ppm" ] && [ ! -L "$old_dir/thumb.ppm" ];then has_thumb=1;fi
        printf '%s %s %s\n' "$item" "$kind" "$has_thumb" || return 75
    done < "$1"
}
mixed_scan() {
    mixed_root_ok && [ -r "$INDEX_AWK" ] && flat_id || return 75
    CAT_SCAN_MOUNT=$flat_mount
    printf '%s\n' "$CAT_SCAN_MOUNT" > "$CAT_RECEIPT" || return 75
    LC_ALL=C;export LC_ALL
    timeout 4 ls -1F "$CLIPS" > "$RUN/movs.$1" || return 75
    if [ -d "$CLIPS/.x2v-meta" ];then
        timeout 4 ls -1F "$CLIPS/.x2v-meta" > "$RUN/meta.$1" || return 75
    else
        [ ! -e "$CLIPS/.x2v-meta" ] && : > "$RUN/meta.$1" || return 75
    fi
    # One filter pass avoids a byte-at-a-time mksh read of every flat MOV.
    { grep -E '^X2V_(PRR|H264|DNG)_[A-Za-z0-9_-]+/$' "$RUN/movs.$1" ||
        [ "$?" = 1 ]; } > "$RUN/dirs.$1" || return 75
    mixed_legacy "$RUN/dirs.$1" > "$RUN/legacy.$1" || return 75
    prior=
    if [ "${2:-0}" = 0 ] || [ "$CAT_EMPTY_MOUNT" != "$flat_mount" ];then
        if [ -s "$REC/catalog.json" ];then prior="$REC/catalog.json";fi
    fi
    timeout 8 awk -v base="$CLIPS" -v prior="$prior" -f "$INDEX_AWK" \
        "$RUN/meta.$1" "$RUN/legacy.$1" "$RUN/movs.$1" > "$CAT_STAGE"
    mixed_rc=$?
    mixed_root_ok && catalog_storage_ready && flat_id && [ "$CAT_SCAN_MOUNT" = "$flat_mount" ] || return 75
    case "$mixed_rc" in
        0) [ -s "$CAT_STAGE" ] || return 75;;
        76) return 76;;
        *) return 75;;
    esac
}
write_catalog() {
    scan_result=0
    mixed_scan "$@" || scan_result=$?
    rm -f "$RUN/meta.$1" "$RUN/movs.$1" "$RUN/legacy.$1" "$RUN/dirs.$1"
    return "$scan_result"
}
