"""Prepare only changed files for inspection. Never modifies an installed release."""
from pathlib import Path
import hashlib
import json
import re
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUT = ROOT / "local-verification/menu-return-13b"
VERSION = "20261213b"
GUI = f"/blackbox/x2v-native-20261011/gui-tracking-{VERSION}/"


def one(src, old, new):
    if src.count(old) != 1:
        raise ValueError("unexpected source: " + old)
    return src.replace(old, new)


def read_baseline():
    base = json.loads((ROOT / "BASELINE.json").read_text())
    if base["version"] != VERSION:
        raise ValueError("review menu integration for new release first")
    archive = ROOT / base["release"] / base["package"]
    if hashlib.sha256(archive.read_bytes()).hexdigest() != base["sha256"]:
        raise ValueError("baseline archive mismatch")
    with tarfile.open(archive) as tree:
        ui = {Path(m.name).name: tree.extractfile(m).read().decode()
              for m in tree if m.name.startswith("payload" + GUI)
              and m.name.endswith((".qml", ".js"))}
        supervisor = tree.extractfile("payload/blackbox/x2v-shutter-" + VERSION + "/supervisor.sh").read().decode()
    return ui, supervisor


def menu(ui):
    handler = "    function consumeVideoHalfPress(event, released) {"
    log = '        if (!event.isAutoRepeat) root.uiLog("video_half_press",'
    main = one(ui["main.qml"], handler, (HERE / "menu-key.inc").read_text() + "\n" + handler)
    main = one(main, log, """        if (!event.isAutoRepeat) {
            if (released) root.releaseMenuHalf();
            else root.videoMenuHalf();
        }
""" + log)
    main = one(main, "        shutterEpoch++;",
               "        shutterEpoch++;\n        root.menuHeld = root.menuDrain = false;")
    main = one(main, "var askedPid = publishedSourcePid, askedEpoch = shutterEpoch;",
               "var askedPid = publishedSourcePid, askedEpoch = shutterEpoch, sample = root.menuGesture;")
    main = one(main, "            if (result.press) root.queueShutterEdges",
               "            if (root.skipMenuCounter(sample, result.count !== null)) return;\n"
               "            if (result.press) root.queueShutterEdges")
    content = "    function keyPressed(event: KeyEvent)"
    settings = "    property bool experimentalOpen:false"
    return {
        "main.qml": main,
        "X2VMainContent.qml": one(ui["X2VMainContent.qml"], content,
            (HERE / "menu-return.inc").read_text() + "\n" + content),
        "ExperimentalVideoUi.qml": one(ui["ExperimentalVideoUi.qml"], settings, settings +
            "\n    readonly property bool menuReturnAllowed: !settings.foreverWarning && !settings.durationOpen"),
    }


def align_boot(supervisor):
    # Staging only; the next loader, UI path and supervisor must be versioned together.
    candidate = one(supervisor, '"$ROOT/gui-tracking-20261212b/main.qml"',
                    f'"$ROOT/gui-tracking-{VERSION}/main.qml"')
    check_boot(candidate)
    return candidate


def check_boot(supervisor):
    """Compare the loader and the file being waited on, not just manifest hashes."""
    root = re.findall(r'^ROOT=(/[^\s]+)$', supervisor, re.M)
    loader = re.findall(r'^LOADER=/system/lib64/libx2v_gui_motion_(\w+)\.so$', supervisor, re.M)
    if len(root) != 1 or loader != [VERSION]:
        raise ValueError("unexpected resource root or GUI loader")
    resolved = supervisor.replace("$ROOT/", root[0]+"/")
    gates = re.findall(r'\[ -f "([^"]*/gui-tracking-[^"]+/main\.qml)" \]', resolved)
    if gates != [GUI+"main.qml"]:
        raise ValueError("supervisor must wait for the loaded GUI: "+repr(gates))


if __name__ == "__main__":
    ui, supervisor = read_baseline()
    OUT.mkdir(parents=True, exist_ok=True)
    changes = menu(ui)
    formatter = Path(sys.executable).with_name("pyside6-qmlformat")
    for name, body in changes.items():
        (OUT / name).write_text(body)
        subprocess.run([formatter, OUT / name], check=True, stdout=subprocess.DEVNULL)
    for name in ("ShutterCounter.js", "BodyKeys.qml"):
        (OUT / name).write_text(ui[name])
    (OUT / "supervisor.sh").write_text(align_boot(supervisor))
    subprocess.run(["sh", "-n", OUT / "supervisor.sh"], check=True)
    subprocess.run(["node", HERE.parent / "verify_keys.js", OUT], check=True)
    print(OUT)
