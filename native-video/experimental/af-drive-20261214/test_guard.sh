#!/bin/sh
set -eu
. "$(dirname "$0")/guard.sh"
box=$(mktemp -d)
trap 'rm -rf "$box"' EXIT
GUARD_ORIG=$box/original
log(){ :; }
sleep(){ :; }
timeout(){
    [ "$2" = odindb-send ] && [ "$3" = -s ] && [ "$5" = -p ] || return 9
    case "$4:$6:$#" in
        system:debug_options:6) printf 'debug_options = %s\n' "$flags";;
        camera:enabled_drive_modes:6) printf 'enabled_drive_modes = %s\n' "$mask";;
        camera:drive_mode:6)
            n=$(cat "$box/current")
            case "$n" in
                0) name=Single;; 1) name=Continuous;; 2) name=SelfTimer;; 3) name=Interval;;
                4) name=ExposureBracketing;; 5) name=FocusBracketing;; 6) name=SlowBurst;; 7) name=MultiShot;;
                wrong) echo 'drive_mode = E_DriveModes_Continuous(6)'; return 0;;
                *) return 1;;
            esac
            printf 'drive_mode = E_DriveModes_%s(%s)\n' "$name" "$n";;
        camera:drive_mode:8)
            [ "$7" = -- ] && [ ! -e "$box/refuse" ] || return 1
            echo "$8" >>"$box/writes"
            echo "$8" >"$box/current";;
        *) return 9;;
    esac
}
flags='E_DebugOption_None(0)'
mask=255
for n in 0 1 2 3 4 5 6 7; do
    > "$box/writes"
    echo "$n" > "$box/current"
    drive_prepare
    drive_guard
    drive_guard
    if [ "$n" = 6 ]; then [ ! -s "$box/writes" ]; else [ "$(cat "$box/writes")" = 6 ]; fi
    ( . "$(dirname "$0")/guard.sh"; GUARD_ORIG=$box/original; drive_restore )
    [ "$(cat "$box/current")" = "$n" ]
    [ ! -e "$GUARD_ORIG" ]
done
for flags in 2097152 2097153 'E_DebugOption_EnableFastCaptureWithSlowBurst(0)' 'Option(2097152)' 09 5_ 18446744073709551616 '' bad '0
error' '0x100' 'x(0)junk' 'x((0)' ; do
    if drive_prepare; then exit 11; fi
    [ ! -e "$GUARD_ORIG" ] && [ "$(cat "$box/current")" = 7 ] || exit 12
done
flags=1
for mask in 191 128 0 63 not_supported; do if drive_prepare; then exit 13; fi; done
mask=255
for n in error wrong 9; do echo "$n" > "$box/current"; if drive_prepare; then exit 14; fi; done
echo 1 > "$box/current"
drive_prepare
flags=2097152
if drive_guard; then exit 15; fi
flags=0
echo 3 > "$box/current"
if drive_guard || drive_prepare; then exit 16; fi
drive_restore
[ "$(cat "$box/current")" = 3 ]
drive_prepare
touch "$box/refuse"
if drive_restore; then exit 17; fi
[ -f "$GUARD_ORIG" ]
rm "$box/refuse"
drive_restore
echo 2 >"$box/current"
echo 6 >"$GUARD_ORIG"
drive_restore
[ "$(cat "$box/current")" = 6 ]
echo 'invalid' >"$GUARD_ORIG"
if drive_restore || drive_prepare; then exit 18; fi
echo 'PASS: 8 prior drives, debug flag, unsupported modes, no reselection, interrupted restore, legacy timer'
