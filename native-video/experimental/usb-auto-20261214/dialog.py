"""Native-prompt request plus one storage receipt; both ends must match."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
def one(s,k,v):
    if s.count(k)!=1:raise ValueError(k)
    return s.replace(k,v)
def patch_supervisor(s):
    s=one(s,'rm -f "$RUN/shutdown-requested" "$RUN/fast-wake-native"',
            'rm -f "$RUN/shutdown-requested" "$RUN/fast-wake-native" "$RUN/phocus.request"')
    s=one(s,'WAKE_USB_T=-10\n',(HERE/'dialog_watch.inc').read_text()+'\nWAKE_USB_T=-10\n')
    s=one(s,'*:rec|*:stop) return 0;; esac\n    if [ "$DESIRED"',
          '*:rec|*:stop) return 0;; esac\n    phocus_request\n    if [ "$DESIRED"')
    gate='[ "$FAST_WAKE_PARK_AT" -lt 0 ] && [ "$USB_RESTORE_PHOTO" = 0 ]; then\n'
    s=one(s,gate+'        return 0\n',gate+'        phocus_photo_window || return 0\n')
    s=one(s,'none 0 %s end\\n','none 0 %s %s end\\n')
    s=one(s,'"$reader" "$stamp" >','"$reader" "$stamp" "$3" >')
    s=one(s,'"$native_reader" >/dev/null','"$native_reader" "$PHOCUS_ID" >/dev/null')
    s=one(s,'usb_token usb_heartbeat usb_end','usb_token usb_heartbeat usb_query usb_end')
    s=one(s,'    case "$usb_heartbeat" in','    case "$usb_query" in ""|*[!0-9]*) return 1;; esac\n    [ "${#usb_query}" -le 16 ] || return 1\n    case "$usb_heartbeat" in')
    s=one(s,'    usb_held=false;', '''    usb_confirm=0; usb_busy_id=0
    if [ "$USB_PACKET_FRESH" = 1 ] && [ "$USB_PROMPT" = 1 ] && [ "$usb_query" = "$PHOCUS_ID" ]; then
        if [ "$USB_PROCESSING" = 0 ] && [ "$USB_WAIT_REASON" = none ]; then
            usb_confirm=$usb_query
        else
            usb_busy_id=$usb_query
        fi
    fi
    usb_held=false;''')
    return one(s,'"usb_hold":', '''"usb_confirm":"'$usb_confirm'","usb_busy_id":"'$usb_busy_id'","usb_hold":''')

def part():
    old=(HERE/'auto.inc').read_text()
    a=old.index('    property var usbLatch:')
    b=old.index('    function readPhocusPreference()')
    c=old.index('    function checkPhocus(v)')
    return old[:a]+(HERE/'dialog_state.inc').read_text()+old[b:c]+(HERE/'dialog_check.inc').read_text()

def patch_main(s):
    return one(s,(HERE/'auto.inc').read_text(),part())
