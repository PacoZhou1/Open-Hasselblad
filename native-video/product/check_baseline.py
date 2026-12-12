"""Reject a mixed or unverified release, offline. No camera or git access."""
import hashlib
import json
from pathlib import Path
import tarfile
import subprocess

ROOT = Path(__file__).resolve().parents[2]
def load(p):
    return json.loads(p.read_text())
def digest(b):
    return hashlib.sha256(b).hexdigest()
def require(ok, what):
    if not ok:
        raise SystemExit("baseline mismatch: " + what)

def check(root=ROOT):
    base = load(root/"BASELINE.json")
    v = base["version"]
    path = root/base["release"]
    meta = load(path/"manifest.json")
    qa = load(path/"verification.json")
    packet = path/base["package"]
    require(base["branch"]=="main" and base["tag"]=="x2v-"+v, "branch / tag")
    require(v==meta["version"]==qa["version"] and base["fallback"]==meta["requires"], "version")
    require(digest(packet.read_bytes())==base["sha256"]==qa["sha256"], "package digest")
    with tarfile.open(packet) as tar:
        names = tar.getnames()
        require(len(names)==len(set(names)) and set(names)=={"payload"+p for p in meta["files"]}, "members")
        parts={p:tar.extractfile("payload"+p).read() for p in meta["files"]}
    require({k:digest(b) for k,b in parts.items()}==meta["files"], "manifest")
    lines=(path/"payload.sha").read_text().splitlines()
    require(sorted(lines)==sorted(f"{h}  payload{p}" for p,h in meta["files"].items()), "installer hashes")
    sup=meta["supervisor"]
    stub="/system/etc/x2v/x2v_video_supervisor_"+v+".sh"
    require(stub.encode() in parts[meta["boot"]] and sup.encode() in parts[stub], "boot chain")
    require(("x2v_video_supervisor_"+base["fallback"]+".sh").encode() in parts[stub], "fallback")
    for key,data in parts.items():
        if key.endswith(".sh"):
            subprocess.run(["sh","-n"],input=data,check=True)
        if key not in (stub,meta["boot"]):
            require(f"{digest(data)}  {key}".encode() in parts[stub], "boot integrity: "+key)
    lib=meta["loader"]
    require(lib.encode() in parts[sup] and digest(parts[lib]).encode() in parts[sup], "loader")
    require(("gui-tracking-"+v).encode("utf-16-le") in parts[lib], "GUI resource path")
    require(str(Path(sup).with_name("session.sh")).encode() in parts[sup], "session")
    loaded=qa["reboot"]
    require(loaded["selector"]==meta["boot"] and loaded["supervisor"]==sup and loaded["loader"]==lib, "running version")
    require(loaded["boot_id_changed"] and loaded["read_only"] and loaded["photo_ready"] and not
            (loaded["active_error"] or loaded["source_pid"] or loaded["input_route"]), "photo recovery")
    tests=qa["device_checks"]
    require(tests["photo_menu_open_and_return"] and tests["playback_fps"], "physical UI")
    clips=tests["physical_shutter"]
    require(sorted(c["fps"] for c in clips)==[24,25,30], "rates")
    for c in clips:
        require(c["frames"]>0 and c["input_route"]==3 and c["accepted_phases"]==["idle","recording"]
                and not (c["error"] or c["lost"] or c["dropped"]), str(c["fps"])+"fps shutter")
    extra=tests["packaged_30fps_extra"]
    require(extra["native_ids_contiguous"] and extra["steady_drops"]==0 and
            extra["seen"]-extra["frames"]==len(extra["miss_seconds"]) and
            all(0<=t<1 for t in extra["miss_seconds"]), "frame timing")
    print(f"PASS: {v}, {len(parts)} packaged files, boot chain, physical controls, recovery")

if __name__=="__main__":
    check()
