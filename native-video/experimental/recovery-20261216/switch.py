"""Mode handoff delta over Z8; no changes to image or shutter routines."""
from pathlib import Path
HERE=Path(__file__).resolve().parent
def one(s,old,new):
    if s.count(old)!=1:raise ValueError(f'expected one {old!r}, got {s.count(old)}')
    return s.replace(old,new)
def code():return (HERE/'manual.inc').read_text()
def supervisor(s):
    s=one(s,'\ncommand_in() {','\n'+code()+'\ncommand_in() {')
    s=one(s,'video_on) set_desired video;', 'video_on) manual_begin; set_desired video;')
    s=one(s,'video_off) set_desired photo;', 'video_off) MODE_COMMAND_ID=$CMD_ID MANUAL_SINCE=-1; set_desired photo;')
    s=one(s,'[ "$S_SES" = up ] || [ "$WOKE" = 1 ] || [ "$JOB_KIND" = enter ] ||',
        '[ "$MANUAL_SINCE" -ge 0 ] || [ "$S_SES" = up ] || [ "$WOKE" = 1 ] || [ "$JOB_KIND" = enter ] ||')
    s=one(s,'    boot_wait && return 0','    boot_wait && return 0\n    manual_wait && return 0')
    s=one(s,'if [ "$1" = enter ]; then PHOTO_BOOT_READY=0;', 'if [ "$1" = enter ]; then now; ENTER_SINCE=$NOW; PHOTO_BOOT_READY=0;')
    s=one(s,'    command_in\n    boot_pref_step','    command_in\n    entry_expire\n    boot_pref_step')
    s=one(s,'"command_id":"\'$CMD_ID\'",','"command_id":"\'$CMD_ID\'","mode_command_id":"\'$MODE_COMMAND_ID\'","entry_wait":"\'$MANUAL_REASON\'",')
    return s

def gate(s):
    return one(s,'    if (String(snapshot.command_id)===request.commandId) request.acknowledged=true;', '''    // A later catalogue refresh, hello or live-view command must not lose
    // the mode acknowledgement. Never accept a receipt from another request.
    if (String(snapshot.command_id)===request.commandId ||
        (request.commandId && snapshot.mode_command_id===request.commandId))
        request.acknowledged=true;''')
