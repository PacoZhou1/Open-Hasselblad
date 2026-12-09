#!/usr/bin/env python3
"""Generate a scoped candidate from q/17s without changing release inputs."""
from difflib import unified_diff
from pathlib import Path
import argparse
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
REL = ROOT / "releases"
GUI = REL / "x2v-20261117h-histogram-candidate/files/blackbox/x2v-native-20261011/gui-tracking-20261117s"
SESSION = REL / "x2v-20261117q-dynamicrows/files/blackbox/x2v-dynamicrows-20261117q/session_q.sh"

def replace_once(text, before, after):
    if text.count(before) != 1:
        raise ValueError(f"Expected exactly one match: {before[:100]!r}")
    return text.replace(before, after, 1)

def update_main(text):
    text = replace_once(text, 'import com.hasselblad.keys\n', 'import com.hasselblad.keys\nimport com.hasselblad.types\n')
    text = replace_once(text, '''    readonly property int videoShutterOverride:
        recorder.videoMode && rec.session === "up" && !nativeShutter && !drive.driveVisible ? 3 : 0
''', '''    // While the video service owns the graph, let the vendor's half-only
    // override forward the key to Qt without starting the still/ToF path.
    // Native full press still uses the same recorder counter.
    readonly property int videoShutterOverride: rec.session !== "up" ? 0 :
        nativeShutter ? HblmTypes.E_CameraKeyOption_OverrideHalfPress :
        recorder.videoMode && !drive.driveVisible ? 3 : 0

    function ensureVideoHalfOverride() {
        if (rec.session !== "up" || !nativeShutter || !rec.fresh ||
                root.publishedSourcePid <= 0 || rec.mode !== "video") return;
        // KeyFocusHandler normally applies the nearest override. Some vendor
        // popups explicitly request None or Listen; reassert half-only after
        // the focus change while leaving a stricter native override alone.
        var camera = FocusProxy.Camera;
        var current = camera.forward_input_events;
        if (current === HblmTypes.E_CameraKeyOption_None ||
                current === HblmTypes.E_CameraKeyOption_Listen) {
            camera.forward_input_events = HblmTypes.E_CameraKeyOption_OverrideHalfPress;
        }
    }
    onVideoShutterOverrideChanged: Qt.callLater(root.ensureVideoHalfOverride)
    onActiveFocusItemChanged: Qt.callLater(root.ensureVideoHalfOverride)
''')
    # Current native AF-C keeps running. An overridden Qt half press is
    # consumed in video viewfinder only; native prompts and review retain
    # their existing half-press navigation.
    text = replace_once(text, '''        Keys.onPressed: (event) => { root.handleVideoZoom(event, false) || root.handleVideoFullPress(event, false); }
        Keys.onReleased: (event) => { root.handleVideoZoom(event, true); root.handleVideoFullPress(event, true); }
''', '''        Keys.onPressed: (event) => {
            if (root.consumeVideoHalfPress(event, false)) return;
            root.handleVideoZoom(event, false) || root.handleVideoFullPress(event, false);
        }
        Keys.onReleased: (event) => {
            if (root.consumeVideoHalfPress(event, true)) return;
            root.handleVideoZoom(event, true); root.handleVideoFullPress(event, true);
        }
''')
    text = replace_once(text, '''    function handleVideoZoom(event, released) {
''', '''    function consumeVideoHalfPress(event, released) {
        if (!event || root.videoShutterOverride !== HblmTypes.E_CameraKeyOption_OverrideHalfPress ||
                !recorder.videoMode || root.stockState() !== "liveview" || !bodyKeys.isHalfPressEvent(event))
            return false;
        if (!event.isAutoRepeat) root.uiLog("video_half_press", {released:released, sourcePid:root.publishedSourcePid});
        event.accepted = true;
        return true;
    }
    function handleVideoZoom(event, released) {
''')
    # This focus scope handles the same Qt event before the Loader's fallback.
    return text

def update_liveview(text):
    text = replace_once(text, '''    signal videoMenuRequested()
''', '''    signal videoMenuRequested()
    property var videoHalfPressHandler: null
''')
    for edge, released in (("Pressed", "false"), ("Released", "true")):
        text = replace_once(text, f'''    Keys.on{edge}: (event)=> {{
        console.info("LiveViewImage.on{edge}", event.key)
''', f'''    Keys.on{edge}: (event)=> {{
        if (root.videoHalfPressHandler && root.videoHalfPressHandler(event, {released})) return;
        console.info("LiveViewImage.on{edge}", event.key)
''')
    return text

def update_session(text):
    text = replace_once(text, '''    [ "$ok" = 1 ] && op setup_dcam_stream_group 13 && wait_idle &&
''', '''    # Claim the native half-only route in the owned service before building
    # the video graph, then recheck before publishing session readiness.
    if [ "$ok" = 1 ]; then
        if arm_video_half_press; then
            log half_press_guard_armed
        else
            log half_press_guard_failed_no_ack; ok=0
        fi
    fi
    [ "$ok" = 1 ] && op setup_dcam_stream_group 13 && wait_idle &&
''')
    text = replace_once(text, '''    cancel_enter && { cancel_restore; return 12; }
    echo "$FPS" > "$LIVE/fps"
''', '''    cancel_enter && { cancel_restore; return 12; }
    if ! ensure_owned_isp_preview "$p"; then
        log isp_preview_not_ready
        if [ "$ENTER_CANCELLED" = 1 ]; then cancel_restore; return 12; fi
        restore_stock
        return 6
    fi
    # A GUI focus change during entry can replace the requested mode. Do not
    # announce ready unless the owned input policy is again acknowledged.
    if ! arm_video_half_press; then
        log half_press_guard_failed_before_publish
        restore_stock
        return 6
    fi
    echo "$FPS" > "$LIVE/fps"
''')
    text = replace_once(text, "\nenter() {\n", "\n" + (HERE / "preview_ready.sh").read_text() + "\nenter() {\n")
    text = replace_once(text, """
enter() {
""", """
# Only used on entry after the owned camera service has been verified.
arm_video_half_press() {
    [ -f "$LIVE/fullpress" ] && [ "$(cat "$LIVE/fullpress")" = 1 ] || return 1
    timeout 3 odindb-send -s camera -p forward_input_events -- 2 >/dev/null 2>&1 &&
        wait_field forward_input_events 'E_CameraKeyOption_OverrideHalfPress\\(2\\)' 3
}
enter() {
""")
    return text

def wire_main(text):
    return replace_once(text, '''            item.videoMenuRequested.connect(root.beginVideoMenu);
''', '''            item.videoMenuRequested.connect(root.beginVideoMenu);
            item.videoHalfPressHandler = root.consumeVideoHalfPress;
''')

def build(out):
    out.mkdir(parents=True, exist_ok=False)
    gui = out / 'gui'
    shutil.copytree(GUI, gui)
    files = (
        (GUI / 'main.qml', gui / 'main.qml', lambda t: wire_main(update_main(t)), 'gui/main.qml'),
        (GUI / 'X2VLiveViewImage.qml', gui / 'X2VLiveViewImage.qml', update_liveview, 'gui/X2VLiveViewImage.qml'),
        (SESSION, out / 'session_q.sh', update_session, 'session_q.sh'),
    )
    patches = []
    for original, dest, update, rel in files:
        before = original.read_text()
        after = update(before)
        dest.write_text(after)
        patches.extend(unified_diff(before.splitlines(keepends=True), after.splitlines(keepends=True),
                                    'a/' + rel, 'b/' + rel))
    (out / 'input.patch').write_text(''.join(patches))

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('out', type=Path)
    build(parser.parse_args().out)
