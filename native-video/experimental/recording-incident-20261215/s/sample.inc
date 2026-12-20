    # One bounded typed snapshot. A transport failure or an enum that the
    # firmware has not documented must use the normal vendor path instead.
    bg sh -c '
        state=$1 temp=$2
        : > "$state"; : > "$temp"
        sample() {
            reply=$(timeout 2 /system/bin/x2v_s9state_f09b20cb health 2>/dev/null) || return 1
            case "$reply" in ""|*[!0-9\ ]*) return 1;; esac
            set -- $reply
            [ "$#" = 3 ] || return 1
            case "$1" in 1) level=Low;; 2) level=Moderate;; 3) level=High;; 4) level=Critical;; *) return 1;; esac
            case "$2" in 1) mode=Active;; 3) mode=Suspend;; 4) mode=Shutdown;; 6) mode=PrepareShutdown;; *) return 1;; esac
            case "$3" in ""|*[!0-9]*|0?*|???????????*) return 1;; esac
            [ "$3" -le 2147483647 ] || return 1
            printf "temperature_status = E_TemperatureStatus_%s(%s)\n" "$level" "$1" > "$temp"
            printf "debug_options = %s\nsystem_state = E_SystemState_%s(%s)\n" "$3" "$mode" "$2" > "$state"
        }
        sample && exit 0
        status=$(timeout 3 odindb-send -s system -p system_state,debug_options,temperature_status 2>/dev/null) || exit 1
        while IFS= read -r line;do
            case "$line" in
              "temperature_status = "*) echo "$line" > "$temp";;
              "debug_options = "*|"system_state = "*) echo "$line" >> "$state";;
            esac
        done <<S9SYS
$status
S9SYS
    ' x2v "$RUN/system_state" "$RUN/temperature"
