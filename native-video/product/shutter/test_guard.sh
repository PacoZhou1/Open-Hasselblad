#!/bin/sh
# Run offline. The mock exposes only the drive field, never invokes camera tools.
set -eu
. "${1:-./drive.sh}"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
GUARD_ORIG=$tmp/original
log(){ :; }
timeout(){
    [ "$2" = odindb-send ] && [ "$6" = drive_mode ] || exit 9
    if [ "$#" -eq 6 ]; then
        n=$(cat "$tmp/current")
        case "$n" in
            2) echo 'drive_mode = E_DriveModes_SelfTimer(2)';;
            error) return 1;;
            *) echo "drive_mode = E_DriveModes_Example($n)";;
        esac
    else
        test ! -f "$tmp/refuse" || return 1
        echo "$8" > "$tmp/current"
    fi
}
for n in 0 1 2 3 4 5 6 7; do
    echo "$n" > "$tmp/current"
    drive_guard && drive_guard || exit 10
    test "$(cat "$tmp/current")" = 2
    ( drive_restore )
    test "$(cat "$tmp/current")" = "$n"
    test ! -f "$GUARD_ORIG"
done
echo 0 > "$tmp/current"
drive_guard
echo 1 > "$tmp/current"
drive_restore
test "$(cat "$tmp/current")" = 1
touch "$tmp/refuse"
if drive_guard; then exit 11; fi
drive_restore
rm "$tmp/refuse"
drive_guard
touch "$tmp/refuse"
if drive_restore; then exit 12; fi
test -f "$GUARD_ORIG"
rm "$tmp/refuse"
drive_restore
test "$(cat "$tmp/current")" = 1
for n in error 23 9; do
    echo "$n" > "$tmp/current"
    if drive_guard; then exit 13; fi
done
echo PASS
