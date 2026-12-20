# One ticket per native USB chooser. Never infer a choice from VBUS.
# The reader is still off on the idle photo screen unless asked or
# following a hold. A request cannot authorize a storage export.
PHOCUS_ID=0
PHOCUS_STARTED=0
phocus_request() {
    [ -f "$RUN/phocus.request" ] || return 0
    IFS= read -r phocus_token 2>/dev/null < "$RUN/phocus.request" || return 0
    case "$phocus_token" in ''|0|*[!0-9]*) return 0;; esac
    [ "${#phocus_token}" -le 16 ] && [ "$phocus_token" != "$PHOCUS_ID" ] || return 0
    phocus_pref=
    IFS= read -r phocus_pref 2>/dev/null < "$PROD/auto-phocus.enabled" || return 0
    [ "$phocus_pref" = 1 ] || return 0
    PHOCUS_ID=$phocus_token
    now; PHOCUS_STARTED=$NOW
    log "usb_chooser_probe $PHOCUS_ID"
}
phocus_photo_window() {
    [ "$USB_NATIVE_HOLD" = 0 ] || return 0
    [ "$PHOCUS_ID" != 0 ] || return 1
    now; [ $((NOW-PHOCUS_STARTED)) -lt 5 ]
}
