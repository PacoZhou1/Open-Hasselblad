"""Overlap independent setup; hardware writes and handover remain serial."""
from fast import READER, SHA
import fast
from patch import one

def session(base):
    s=fast.session(base)
    s=one(s,'    [ "$(cat "$LIVE/session" 2>/dev/null)" = up ] && { echo up; return 0; }',
        '''    ep_old=
    IFS= read -r ep_old 2>/dev/null < "$LIVE/session" || :
    [ "$ep_old" = up ] && { echo up; return 0; }''')
    s=one(s,'    mkdir -p "$LIVE" "$HOME_DIR" "$CLIPS"\n    touch "$LIVE/video-afc.stop"', '''    if [ ! -d "$LIVE" ] || [ ! -d "$HOME_DIR" ] || [ ! -d "$CLIPS" ];then
        mkdir -p "$LIVE" "$HOME_DIR" "$CLIPS" || return 4
    fi
    : > "$LIVE/video-afc.stop" || return 4''')
    a=s.index('    rm -f "$LIVE/vot-state.json"',s.index('enter() {\n    ENTERING=1'))
    b=s.index("    printf '0",a)
    block=s[a:b]
    assert block.count('rm -f')==3
    s=s[:a]+block.strip('\n').replace('\n    rm -f','')+' || return 4\n'+s[b:]
    s=one(s,'    log "owned_service pid=$p pgid=$(cut -d\\x27 \\x27 -f5 /proc/$p/stat) self_pgid=$(cut -d\\x27 \\x27 -f5 /proc/$$/stat)"'.replace('\\x27',"'"),'''    log "owned_service pid=$p"''')
    # Start the already resident receiver's prep operation, then re-enable
    # the viewfinder state. There can be no other command until ack.
    s=one(s,'    entry_now; ep_end=$((ep_now+15))\n    until s9_status',
          '''    entry_now; ep_end=$((ep_now+15))
}
s9_wait_prep() {
    until s9_status''')
    s=one(s,'    if ! s9_preview; then',
          '''    if ! s9_wait_prep || ! s9_preview; then''')
    return s

def supervisor(base):
    s=fast.supervisor(base)
    a=s.index('        e=$(timeout 2 odindb-send -s error -p active_error')
    b=s.index('        export_bit=',a)
    orig=s[a:b]
    # Share neither state nor command channel with camera controls.
    # All camera methods still run in the original, serial order.
    s=s[:a]+'''        if [ "$4" = video:down ];then
            timeout 2 odindb-send -s error -p active_error > "$dest.error" 2>/dev/null &
            ep_error_pid=$!
            ok=1
            raw=$(timeout 2 odindb-send -s storage -p export_storage_to_pc,ptp_mode_enabled,storage_processing_counter,format_active,remove_active 2>/dev/null) || ok=0
            wait "$ep_error_pid" && [ "$ok" = 1 ] || exit 1
            IFS= read -r e < "$dest.error" || exit 1
            case "$e" in "active_error = false") prompt=0;; "active_error = true") prompt=1;; *) exit 1;; esac
        else
'''+orig+'''        fi
'''+s[b:]
    return one(s,'"$native_reader" "$PHOCUS_ID" >/dev/null','"$native_reader" "$PHOCUS_ID" "$DESIRED:$S_SES" >/dev/null')
