"""Connect one transaction to the existing serialized supervisor, never to the video shutter."""
from ui_stage import HERE,one,settings

def controller(s,folder):
    s=one(s,'        TRIM_T=$NOW\n','        TRIM_T=$NOW\n        six_opt_in\n')
    s=one(s,'start_job() {',(HERE/'six-controller.inc').read_text().replace('@DIR@',folder)+'\nstart_job() {')
    s=one(s,'    case "$JOB_KIND" in\n        enter)\n','''    case "$JOB_KIND" in
        six)
            SIX_STAGE=done; SIX_RC=$rc
            SIX_FIX=0
            if [ -e "$SIX_DIR/six-active" ]; then SIX_FIX=1; SIX_TRIED=1;fi;;
        enter)
''')
    s=one(s,'    case "$cmd" in\n        hello)', '''    if [ "$JOB_KIND" = six ] && [ "$cmd" != hello ];then return 0;fi
    case "$cmd" in
        still_six)
            if ! six_start capture "$id"; then
                SIX_TICKET=$id; SIX_STAGE=done; SIX_RC=30
            fi;;
        hello)''')
    s=one(s,'    fast_wake_converge && return 0','''    if [ "$SIX_FIX" = 1 ] && [ "$SHUTDOWN" = 0 ] && [ "$BOOT_REPAIR" = 0 ] &&
        [ "$PENDING_EXIT" = 0 ] && [ "$S_SES" = down ]; then
        if [ "$SIX_TRIED" = 0 ] && [ "$GUI_OK" = 1 ];then
            six_start recover "recovery-$$" && SIX_TRIED=1
        fi
        if [ "$DESIRED" = video ];then
            set_desired photo
            DETAIL="请先恢复拍照设置"
        fi
        return 0
    fi
    fast_wake_converge && return 0''')
    s=one(s,'[ "$JOB_KIND" = exit ] || [ "$FAST_WAKE_PARK_AT"', '[ "$JOB_KIND" = six ] || [ "$JOB_KIND" = exit ] || [ "$FAST_WAKE_PARK_AT"')
    s=one(s,'    p=\'{"schema":1,','    [ "$JOB_KIND" != six ] || six_update\n    p=\'{"schema":1,')
    return one(s, '''"job_kind":"'$JOB_KIND'"''',
        '''"six_available":'$SIX_AVAILABLE',"six_stage":"'$SIX_STAGE'","six_rc":'$SIX_RC',"six_ticket":"'$SIX_TICKET'","job_kind":"'$JOB_KIND'"''')

def ui(s):
    s=one(s,'(v.mode==="photo" && v.photo_ready===false)', '(v.mode==="photo" && v.photo_ready===false && v.job_kind!=="six")')
    s=one(s,'    function pollRec() {',(HERE/'six-ui.inc.qml').read_text()+'\n    function pollRec() {')
    s=one(s,'            usbHold = v.usb_hold === true;', '            usbHold = v.usb_hold === true;\n            root.reviewSix(v)')
    return one(s,'            ExperimentalVideoUi {','''            ExperimentalVideoUi {
                sixAvailable: root.sixAvailable
                sixPhoto: root.sixAllowed
                onSixRequested: root.askSix()''')

def menu(s):
    s=one(s,'    property bool experimentalOpen:', '''    property bool sixAvailable: false
    property bool sixPhoto: false
    signal sixRequested()
    property bool experimentalOpen:''')
    s=one(s,'menuReturnAllowed: !settings.foreverWarning', 'menuReturnAllowed: !settings.sixConfirm && !settings.foreverWarning')
    return one(s,'ExperimentalVideoSettings { id:settings','''ExperimentalVideoSettings { id:settings
        sixAvailable: root.sixAvailable
        sixPhoto: root.sixPhoto
        onSixRequested: root.sixRequested()''')
