"""Next offline delta only. Apply to sealed Q session in memory, never in place."""
from pathlib import Path
import hashlib
from patch import HERE,one
T=HERE.parents[2]/'local-verification/remaining-20261214'
S0=T/'trial-j/turnq/session.sh'
def source():
    raw=S0.read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='655906b18de513c80711da14c3d9a34eb9c45288bd8db4665e9fd493377540bb'
    return raw.decode()
def patch(s):
    # entry_idle's snapshot already includes these values. After group 13
    # the vendor GUI may legitimately report Still14bitHs (observed on Q).
    s=one(s,'                any) return 0;;','''                any) return 0;;
                display)
                    if [ "$ep_live" = 'E_LiveViewState_Active(1)' ];then
                        case "$ep_group" in
                            'E_StreamGroup_LiveviewRawCalib(13)'|'E_StreamGroup_Still14bitHs(18)') return 0;;
                        esac
                    fi;;''')
    s=one(s,'    ep_service=$p; entry_idle normal 40 || ok=0',
            '    ep_live=unavailable ep_group=unavailable\n    ep_service=$p; entry_idle normal 40 || ok=0')
    a=s.index('    r=$(timeout 8 odindb-send -s camera -m set_live_view true',s.index('enter() {\n    ENTERING=1'))
    b=s.index('    cancel_enter &&',a)
    assert 'entry_idle any 10' in s[a:b] and 'live_view_shown_failed' in s[a:b]
    s=s[:a]+'''    if ! timeout 8 odindb-send -s camera -m set_live_view true >>"$LOG" 2>&1 ||
       ! entry_idle display 3; then
        log "live_view_not_confirmed live=${ep_live:-unknown} group=${ep_group:-unknown}"
        if cancel_enter; then cancel_restore; return 12; fi
        e=$(err)
        restore_stock
        [ "$e" = none ] && return 6
        return 10
    fi
'''+s[b:]
    s=one(s,'s9_prepare() {',r'''s9_first_idle() {
    # Reject a stale/fallback frame from a previous rate or recording.
    # The schema, marker and exact ordering come from our own local writer.
    case "$FPS" in
        24) ep_tag=GROUP13_MODE21C24_PRR_RESIDENT_V1;;
        25) ep_tag=GROUP13_MODE21C25_PRR_AF_V1;;
        30) ep_tag=GROUP13_MODE21D30_PRR_AF_V1;;
        *) return 1;;
    esac
    ep_before_raw=$ep_raw; ep_before_pv=$ep_pv
    s9_status || return 1
    case "$ep_json" in
      '{"schema":1,"token":"'"$ep_tag"'","state":"idle","seq_ack":1,"clip":"",'*',"isp_view":1,'*',"guard":1,'*) ;;
      *) return 1;;
    esac
    [ "$ep_raw" -ge "$ep_before_raw" ] && [ "$ep_pv" -ge "$ep_before_pv" ] &&
        [ "$ep_raw" -gt 0 ] && [ "$ep_pv" -ge 3 ]
}
s9_prepare() {''')
    # Discard only an old session's marker at the same time as stale status.
    # A late guard-loss marker must never be cleared by publishing "up".
    s=one(s,'    rm -f "$LIVE/status.json" "$LIVE/preview.ppm" "$LIVE/preview.gen" "$LIVE/shutter" "$LIVE/fullpress"',
         '''    rm -f "$LIVE/status.json" "$LIVE/preview.ppm" "$LIVE/preview.gen" "$LIVE/shutter" "$LIVE/fullpress" "$LIVE/drive-lost" || {
        log stale_state_cleanup_failed; echo down > "$LIVE/session"; return 4;
    }''')
    a=s.index('    log s9_inputs_live')
    b=s.index('    video_af_start\n',a)
    assert 'rm -f "$LIVE/drive-lost"' in s[a:b]
    return s[:a]+'''    if cancel_enter;then cancel_restore;return 12;fi
    if ! entry_owner "$ep_service" || [ -e "$LIVE/drive-lost" ] ||
       ! s9_first_idle ||
       ! IFS= read -r ep_full < "$LIVE/fullpress" || [ "$ep_full" != 1 ]; then
        log entry_changed_before_publish
        restore_stock
        return 6
    fi
    log s9_inputs_live
    if ! echo "$FPS" > "$LIVE/fps" || ! echo up > "$LIVE/session";then
        log entry_publish_failed
        restore_stock
        return 6
    fi
'''+s[b:]
