# Private dry output until the scan has ended on the same mounted SSD.
flat_scan() {
    [ -d "$CLIPS/.x2v-meta" ] && [ ! -L "$CLIPS/.x2v-meta" ] &&
        [ ! -L "$CLIPS" ] || return 77
    # ls -F distinguishes directories and links; exFAT files may end in '*'.
    LC_ALL=C timeout 4 ls -1F "$CLIPS/.x2v-meta" >"$RUN/meta.$1" || return 75
    LC_ALL=C timeout 4 ls -1rF "$CLIPS" >"$RUN/movs.$1" || return 75
    LC_ALL=C timeout 6 awk -v base="$CLIPS" -f "$INDEX_AWK" "$RUN/meta.$1" "$RUN/movs.$1" >"$REC/catalog.flat.$1" || return 77
    [ -s "$REC/catalog.flat.$1" ] && catalog_storage_ready || return 75
    flat_id && [ "$flat_before" = "$flat_mount" ] || return 75
    mv -f "$REC/catalog.flat.$1" "$REC/catalog.json" || return 75
}
flat_id() {
    flat_mount=
    while read -r id parent device root point other; do
        if [ "$point" = /mnt/media_rw/ssd ]; then
            flat_mount="$id:$device"; return 0
        fi
    done </proc/self/mountinfo
    return 1
}
write_catalog() {
    catalog_storage_ready || return 75
    flat_rc=0
    if [ -r "$INDEX_AWK" ] && flat_id; then
        flat_before=$flat_mount
        flat_scan "$1" || flat_rc=$?
        rm -f "$RUN/meta.$1" "$RUN/movs.$1" "$REC/catalog.flat.$1"
        case "$flat_rc" in
            0) log "catalog_flat ok"; return 0;;
            77) flat_id && [ "$flat_before" = "$flat_mount" ] || return 75;;
            *) return 75;;
        esac
    fi
    catalog_legacy "$@"
}
