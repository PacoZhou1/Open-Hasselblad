#!/usr/bin/env python3
"""Exercise the actual generated routing functions and native ACK gate."""
from pathlib import Path
import json
import re
import subprocess
import sys
import tempfile

def run(out):
    session = (out / "session_q.sh").read_text()
    qml = (out / "gui/main.qml").read_text()
    gate = re.search(r"^arm_video_half_press\(\) \{\n.*?^\}", session, re.M | re.S).group()
    script = """
source_gate() {
    RC=0; ACK=0
    timeout() {
        [ "$*" = "3 odindb-send -s camera -p forward_input_events -- 2" ] || return 99
        printf 'set\n' >> "$LIVE/log"
        return "$RC"
    }
    wait_field() {
        [ "$1" = forward_input_events ] && [ "$3" = 3 ] || return 99
        printf '%s\n' 'E_CameraKeyOption_OverrideHalfPress(2)' | grep -Eqx "$2" || return 99
        printf 'read\n' >> "$LIVE/log"
        return "$ACK"
    }
}
source_gate
"""
    with tempfile.TemporaryDirectory() as directory:
        results = []
        for name, marker, rc, ack, code, calls in (
            ("missing_native_gate", None, 0, 0, 1, ""),
            ("unarmed_native_gate", "0", 0, 0, 1, ""),
            ("rejected_native_write", "1", 1, 0, 1, "set\n"),
            ("no_native_readback", "1", 0, 1, 1, "set\nread\n"),
            ("native_half_only_confirmed", "1", 0, 0, 0, "set\nread\n"),
        ):
            live = Path(directory)
            marker_path, log = live / "fullpress", live / "log"
            marker_path.unlink(missing_ok=True)
            log.unlink(missing_ok=True)
            if marker is not None:
                marker_path.write_text(marker + "\n")
            cmd = script + gate + f'\nLIVE="$1"; RC={rc}; ACK={ack}\narm_video_half_press\n'
            p = subprocess.run(["sh", "-c", cmd, "test", directory])
            assert p.returncode == code and (log.read_text() if log.exists() else "") == calls, name
            results.append(name)
    setup = session.index('op setup_dcam_stream_group 13 && wait_idle')
    assert session.index('if arm_video_half_press;') < setup
    assert setup < session.index('if ! arm_video_half_press;') < session.index('echo up > "$LIVE/session"')
    policy = re.search(r"    function ensureVideoHalfOverride\(\) \{.*?\n    \}", qml, re.S).group()
    handler = re.search(r"    function consumeVideoHalfPress\(event, released\) \{.*?\n    \}", qml, re.S).group()
    program = r"""
const assert=require('node:assert/strict');
const HblmTypes={E_CameraKeyOption_None:0,E_CameraKeyOption_Listen:1,E_CameraKeyOption_OverrideHalfPress:2};
let wrote=0, option=0, logs=0;
const FocusProxy={Camera:{get forward_input_events(){return option},
   set forward_input_events(v){++wrote;option=v}}};
const rec={mode:"video",session:"up",fresh:true};
const recorder={videoMode:true}; let nativeShutter=true;
let screen='liveview';
const root={publishedSourcePid:41, videoShutterOverride:2,stockState:()=>screen,uiLog:()=>++logs};
const bodyKeys={isHalfPressEvent:e=>e.key===65};
""" + policy + "\n" + handler + r"""
ensureVideoHalfOverride();assert.equal(option,2);assert.equal(wrote,1);
ensureVideoHalfOverride();assert.equal(wrote,1);
option=3;ensureVideoHalfOverride();assert.equal(option,3);
rec.fresh=false;option=0;ensureVideoHalfOverride();assert.equal(wrote,1);
rec.fresh=true;rec.session='down';ensureVideoHalfOverride();assert.equal(wrote,1);
rec.session='up';rec.mode='photo';ensureVideoHalfOverride();assert.equal(wrote,1);
rec.mode='video';root.publishedSourcePid=0;ensureVideoHalfOverride();assert.equal(wrote,1);
root.publishedSourcePid=41;nativeShutter=false;ensureVideoHalfOverride();assert.equal(wrote,1);
nativeShutter=true;
const full={key:69,accepted:false};assert.equal(consumeVideoHalfPress(full,false),false);assert.equal(full.accepted,false);
const half={key:65,isAutoRepeat:false};assert.equal(consumeVideoHalfPress(half,false),true);assert.equal(half.accepted,true);
assert.equal(consumeVideoHalfPress(half,true),true);assert.equal(logs,2);
assert.equal(consumeVideoHalfPress({...half,isAutoRepeat:true},false),true);assert.equal(logs,2);
screen='usb_connected';assert.equal(consumeVideoHalfPress(half,false),false);
screen='liveview';recorder.videoMode=false;assert.equal(consumeVideoHalfPress(half,false),false);
"""
    subprocess.run(["node","-e",program],check=True)
    subprocess.run(["sh","-n",str(out / "session_q.sh")],check=True)
    print(json.dumps({"shell_gate": results, "gate_before_setup_and_before_ready": True,
                      "qml_function_assertions": 18, "scope":"host only"}))

if __name__ == "__main__":
    run(Path(sys.argv[1]))
