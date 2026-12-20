# One optional observation only during normal entry. No camera writes.
# A missing field or old sample falls back to the two original reads.
joint_entry_read() {
    joint_owner=
    entry_owner "$ep_service" && ! cancel_enter || return 1
    joint_q="$BUSY,$IDLE,exposures_processing_counter,$STATE"
    joint_q="$joint_q,touch_tracking,arbitrary_tracking,focus_point,af_status,find_focus_extended_active,start_session_active,stop_session_active"
    joint_rx=$(timeout 3 odindb-send -s camera -p "$joint_q" 2>/dev/null) || return 1
    s9_clock || return 1
    joint_at=$s9_ticks
    joint_graph= joint_af=
    while IFS= read -r joint_line; do
        case "$joint_line" in
            touch_tracking\ *|arbitrary_tracking\ *|focus_point\ *|af_status\ *|find_focus_extended_active\ *|start_session_active\ *|stop_session_active\ *)
                joint_af="$joint_af$joint_line
";;
            find_focus_active\ *)
                joint_graph="$joint_graph$joint_line
"
                joint_af="$joint_af$joint_line
";;
            *)
                joint_graph="$joint_graph$joint_line
";;
        esac
    done <<X2V_JOINT
$joint_rx
X2V_JOINT
    ep_reply=${joint_graph%?}
    entry_parse_graph || return 1
    joint_owner=$ep_service
}
joint_snapshot_once(){
    case "$1" in
        normal)
            if [ "$joint_enabled" = 1 ];then
                joint_entry_read && return 0
                joint_enabled=0
            fi;;
    esac
    joint_owner=
    entry_read
}
joint_consume(){
    [ -n "$joint_owner" ] || return 1
    local who="$joint_owner"
    joint_owner=
    [ "$who" = "$af_intent_pid" ] && [ "$who" = "$ep_service" ] &&
    [ -n "$joint_af" ] && entry_owner "$who" && ! cancel_enter &&
    s9_clock && [ "$s9_ticks" -ge "$joint_at" ] && [ "$((s9_ticks-joint_at))" -le 20 ] || return 1
    ep_af=${joint_af%?}
    joint_af=
    entry_parse_intent
}
joint_enabled=1
joint_owner=
