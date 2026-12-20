# A still job and the video graph never overlap. The ticket survives newer GUI commands.
SIX_DIR=@DIR@
SIX_TICKET= SIX_STAGE= SIX_RC=0 SIX_FIX=0 SIX_TRIED=0
[ ! -f "$SIX_DIR/six-active" ] || SIX_FIX=1
six_start(){
    [ -z "$JOB" ] && [ "$PENDING_EXIT" = 0 ] && [ "$SHUTDOWN" = 0 ] &&
    [ "$USB_NATIVE_HOLD" = 0 ] && [ "$S_SES" = down ] && [ "$BOOT_REPAIR" = 0 ] &&
    [ "$BOOT_FAILURE" = 0 ] && [ ! -e "$GUARD_ORIG" ] &&
    [ ! -e "$LIVE/service.pid" ] && [ ! -e "$RUN/shutdown-requested" ] &&
    { [ "$PHOTO_BOOT_READY" = 1 ] || [ -f "$LIVE/photo-ready" ]; } || return 1
    if [ "$1" = capture ];then
        [ "$DESIRED" = photo ] && [ "$BOOT_PENDING" = 0 ] && usb_mounted_rw || return 1
    fi
    SIX_TICKET=$2
    SIX_STAGE=setup
    SIX_RC=0
    JOB_KIND=six
    rm -f "$RUN/six"
    sh "$SIX_DIR/six-job.sh" "$SIX_TICKET" "$1" > "$PROD/job-six.out" 2>&1 &
    JOB=$!
    log "job_start six $1 ticket=$SIX_TICKET pid=$JOB"
}
six_update(){
    if [ "$JOB_KIND" = six ] && [ -f "$RUN/six" ];then
        read -r owner6 stage6 <"$RUN/six" || return 0
        [ "$owner6" = "$SIX_TICKET" ] || return 0
        case "$stage6" in setup|capture|restore|align|merge) SIX_STAGE=$stage6;; esac
    fi
}
# Keep the new row independent from daily recording, including during staging.
six_opt_in(){
    SIX_AVAILABLE=false
    [ ! -f "$SIX_DIR/allow-auto6" ] || SIX_AVAILABLE=true
}
six_opt_in
