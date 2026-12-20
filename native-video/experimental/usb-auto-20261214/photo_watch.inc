# Stock photo mode normally publishes no wake packets. A cable edge may
# briefly start the existing error/storage reader; only the OEM dialog
# and the existing GUI policy decide whether to select Phocus.
PHOTO_LINK=
PHOTO_PROBE_UNTIL=-1
photo_usb_window() {
    photo_link=
    IFS= read -r photo_link 2>/dev/null < /sys/class/udc/f9800000.usb/state || photo_link=
    case "$photo_link" in
        ''|'not attached') photo_link=absent;;
        configured) ;;
        *) photo_link=negotiating;;
    esac
    if [ "$photo_link" != "$PHOTO_LINK" ]; then
        PHOTO_LINK=$photo_link
        PHOTO_PROBE_UNTIL=-1
        photo_opt=
        if [ "$photo_link" != absent ] &&
           IFS= read -r photo_opt 2>/dev/null < "$PROD/auto-phocus.enabled" &&
           [ "$photo_opt" = 1 ]; then
            now
            PHOTO_PROBE_UNTIL=$((NOW+5))
            log "photo_usb_probe $photo_link"
        fi
    fi
    # Do not strand a hold when the user dismisses a question, unplugs
    # during the dialog or hands back mass storage after the short window.
    [ "$USB_NATIVE_HOLD" = 0 ] || return 0
    [ "$PHOTO_PROBE_UNTIL" -ge 0 ] || return 1
    now
    [ "$NOW" -lt "$PHOTO_PROBE_UNTIL" ]
}
