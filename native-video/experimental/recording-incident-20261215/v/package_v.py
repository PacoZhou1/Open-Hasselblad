"""One increment over U. Monotone presentation and fewer external tools."""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'u'))
import package_u as u
import progress
from progress import one

def adapt(name,data):
    b=progress.adapt(name,data)
    if name=='main.qml':
        s=b.decode()
        s=one(s,'        clockOwner=0\n        clockWritten=0','        clockOwner=0')
        s=one(s,'    function followDisplay(v) {','''    function followDisplay(v) {
        // Keep the final high-water mark through the change of bindings
        // to "finalizing". It is cleared for every other phase and before
        // any new recording, even if the previous save notice was skipped.
        if (v.phase!=="recording" && v.phase!=="finalizing") clockWritten=0''')
        s=one(s,'        if(name==="start") root.watchFirst(id)','''        if(name==="start") {
            root.stopDisplayClock()
            root.clockWritten=0
            root.watchFirst(id)
        }''')
        s=one(s,'        confirmedTicks:rec.phase==="recording" && recorder.rawRate>0','        confirmedTicks:recorder.rawRate>0')
        s=one(s,'        if(clockRequest===v.command_id && clockOwner===v.source_pid && clockProfile===v.profile_id) return',
            '''        var written=Number.isSafeInteger(v.frames) && v.frames>0 ? v.frames : 0
        if(clockRequest===v.command_id && clockOwner===v.source_pid && clockProfile===v.profile_id) {
            clockWritten=Math.max(clockWritten,written)
            return
        }
        clockWritten=written''')
        return s.encode()
    if name=='supervisor.sh':
        s=b.decode()
        s=one(s,"""log() { read up rest < /proc/uptime; printf '%s %s\\n' "$up" "$*" >> "$LOG"; }""",
          """if [ -n "${KSH_VERSION:-}" ];then
    report_line(){ print -r -- "$1"; }
else
    report_line(){ printf '%s\\n' "$1"; }
fi
log() { read up rest < /proc/uptime; report_line "$up $*" >> "$LOG"; }""")
        s=one(s,r"""    printf '%s\n' "$p" > "$RUN/state.json.tmp" && mv -f "$RUN/state.json.tmp" "$RUN/state.json"
    PUB=$p""",
          '''    if report_line "$p" > "$RUN/state.json.tmp" && mv -f "$RUN/state.json.tmp" "$RUN/state.json"; then
        PUB=$p
    fi''')
        s=one(s,r'''        printf "temperature_status = E_TemperatureStatus_%s(%s)\n" "$level" "$1" > "$temp"
            printf "debug_options = %s\nsystem_state = E_SystemState_%s(%s)\n" "$3" "$mode" "$2" > "$state"''',
          '''        echo "temperature_status = E_TemperatureStatus_$level($1)" > "$temp" || return 1
            { echo "debug_options = $3"; echo "system_state = E_SystemState_$mode($2)"; } > "$state"''')
        return s.encode()
    return b
def main():
    u.adapt=adapt;u.V='20261215v';u.G=u.t.G.replace(u.T,u.V)
    u.OUT=u.t.OUT.parent/'v'
    u.main()
if __name__=='__main__':main()
