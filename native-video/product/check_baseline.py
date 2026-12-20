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

def check_layers(root, base, meta, qa, parts):
    """Resolve the installed files from the exact archives, not the working tree."""
    quality, guard = [root / p for p in base["dependencies"]]
    paths = [quality, guard, root / base["release"]]
    versions = qa["requires"] + [base["version"]]
    require(versions == ["20261212b", "20261213a", "20261213b"], "release chain")
    require(meta["requires"] == meta["fallback"] == qa["direct_fallback"] == versions[1], "direct fallback")
    archives = {}
    for folder, version in zip(paths, versions):
        packet = folder / f"x2v-{version}-package.tar"
        archives[str(packet.relative_to(root))] = digest(packet.read_bytes())
    require(archives == qa["packages"], "archive chain")
    runtime = dict(parts)
    with tarfile.open(quality/"x2v-20261212b-package.tar") as tar:
        for p, h in load(quality/"manifest.json")["files"].items():
            data = tar.extractfile("payload"+p).read()
            require(digest(data) == h, p)
            runtime[p] = data
    with tarfile.open(guard/"x2v-20261213a-package.tar") as tar:
        for name in tar.getnames():
            src = root/"native-video/product/shutter" if name == "publish.sh" else guard
            data = tar.extractfile(name).read()
            require((src/name).read_bytes() == data, "guard copy: "+name)
            if name.endswith(".sh"):
                subprocess.run(["sh","-n"], input=data, check=True)
            if name in ("session.sh", "supervisor.sh", "af-watch.sh"):
                runtime["/blackbox/x2v-shutter-20261213a/"+name] = data
            elif name.startswith("x2v_"):
                runtime["/system/etc/x2v/"+name] = data
    for version, prev in zip(reversed(versions), ["20261213a", "20261212b", "20261212a"]):
        stub = runtime[f"/system/etc/x2v/x2v_video_supervisor_{version}.sh"]
        boot = runtime[f"/system/etc/x2v/x2v_product_boot_{version}.sh"]
        require(f"x2v_video_supervisor_{version}.sh".encode() in boot and
                f"x2v_video_supervisor_{prev}.sh".encode() in stub, "fallback "+version)
        table = stub.decode().split("<<'X2V_FILES'\n",1)[1].split("\nX2V_FILES",1)[0]
        files = {p:h for h,p in (s.split("  ",1) for s in table.splitlines())}
        require(files and all(p in runtime and digest(runtime[p]) == h for p,h in files.items()), "boot files "+version)
        if version == base["version"]:
            require(files == meta["runtime"] and table.splitlines() == (paths[-1]/"runtime.sha").read_text().splitlines(), "runtime hash list")
    sup = runtime[meta["supervisor"]]
    session = "/blackbox/x2v-shutter-20261213a/session.sh"
    require(session.encode() in sup and b"drive_guard" in runtime[session], "guard session")
    startup = qa["startup"]
    require(qa["installed"] and startup["new_boot_id"] and startup["runtime_sha_match"]
            and startup["system_read_only"] and not startup["error"], "boot confirmation")
    require(all(startup[k]==base["version"] for k in ("supervisor","selected_boot","loaded_gui"))
            and startup["keys"]=="None" and startup["state"]=="photo" and startup["live_view"]=="Active", "recovery")
    clips=load(guard/"verification.json")["physical_30"]
    require({c["lens"] for c in clips}=={"XCD 55V","XCD 90V"} and
            all(c["frames"]>0 and not (c["dropped"] or c["lost"]) for c in clips), "30fps clips")
    require(any(c.get("forwarded_edges")==2 and c["source_unchanged"] for c in clips), "physical trigger")
    print("PASS: 20261213b, three packages, boot, fallback, UI, 30fps shutter and recovery")

    return runtime


def check_field_chain(root, base):
    """Check the archived predecessor first, then resolve each incremental overlay."""
    predecessor = load(root / base["previous_archive"])
    folders = base["dependencies"] + [base["release"]]
    prefix = predecessor["dependencies"] + [predecessor["release"]]
    require(folders[:len(prefix)] == prefix, "previous baseline")
    runtime = check(root, predecessor)
    prev, prev_sha = predecessor["version"], predecessor["sha256"]
    for rel in folders[len(prefix):]:
        path = root / rel
        m = load(path / "manifest.json")
        v = m["version"]
        require(m["requires"] == m["fallback"] == prev, "fallback "+v)
        if "parent_sha" in m:
            require(m["parent_sha"] == prev_sha, "parent package "+v)
        package = path / m["package"]
        require(digest(package.read_bytes()) == m["sha256"], "archive "+v)
        for line in (path/"tools.sha").read_text().splitlines():
            expected, name = line.split("  ", 1)
            require(digest((path/name).read_bytes()) == expected, v+" "+name)
        with tarfile.open(package) as tar:
            names = tar.getnames()
            require(len(names) == len(set(names)) and set(names) == {"payload"+p for p in m["files"]}, "members "+v)
            for p, expected in m["files"].items():
                data = tar.extractfile("payload"+p).read()
                require(digest(data) == expected, v+" "+p)
                runtime[p] = data
        checks = (path/"payload.sha").read_text().splitlines()
        require(sorted(checks) == sorted(h+"  payload"+p for p,h in m["files"].items()), "installer "+v)
        boot, stub = runtime[m["boot"]], runtime[m["stub"]]
        require(m["stub"].encode() in boot and m["supervisor"].encode() in stub, "boot "+v)
        require(("x2v_product_boot_"+prev+".sh").encode() in stub or
                ("x2v_video_supervisor_"+prev+".sh").encode() in stub, "fallback script "+v)
        table = stub.decode().split("<<'X2V_FILES'\n",1)[1].split("\nX2V_FILES",1)[0]
        require(table.splitlines() == (path/"runtime.sha").read_text().splitlines(), "boot hashes "+v)
        require({p:h for h,p in (line.split("  ",1) for line in table.splitlines())} == m["runtime"], "runtime "+v)
        for p, expected in m["runtime"].items():
            require(p in runtime and digest(runtime[p]) == expected, "inherited "+p)
        prev, prev_sha = v, m["sha256"]
    require(base["branch"] == "main" and base["tag"] == "x2v-"+v and base["version"] == v, "branch/tag")
    require(base["sha256"] == prev_sha and base["package"] == package.name and
            base["fallback"] == m["fallback"] and base["firmware"] == m["firmware"], "baseline")
    qa = load(root/base["installed_verification"])
    require(qa["installed"] and qa["boot_approved"] and qa["version"] == v and qa["package"] == prev_sha
            and qa["actual_loader"] == m["loader"] and qa["supervisor"] == m["supervisor"], "installed receipt")
    if "owner_checks" in base:
        require(root/base["installed_verification"] == path/"verification.json"
                and qa["firmware"] == m["firmware"] and qa["fallback"] == m["fallback"]
                and qa["selected_boot"] == m["boot"] and qa["boot_id_changed"]
                and qa["runtime_verified"] == len(m["runtime"]) and qa["rollback_files_verified"]
                and qa["system_read_only"] and qa["usb_restored"] and qa["active_error"] is False,
                "device handback "+v)
        accepted = qa.get("owner_acceptance", {})
        require(base["owner_checks"] and all(accepted.get(key) is True for key in base["owner_checks"]),
                "missing owner acceptance "+v)
    print(f"PASS: {v}, {len(folders)} archives, {len(m['runtime'])} runtime files, boot, fallback and installed receipt")
    return runtime


def check(root=ROOT, base=None):
    if base is None:
        base = load(root/"BASELINE.json")
    if "previous_archive" in base:
        return check_field_chain(root, base)
    v = base["version"]
    path = root/base["release"]
    meta = load(path/"manifest.json")
    qa = load(path/"verification.json")
    packet = path/base["package"]
    require(base["branch"]=="main" and base["tag"]=="x2v-"+v, "branch / tag")
    require(v==meta["version"]==qa["version"] and base["fallback"]==meta["requires"], "version")
    receipt = qa["packages"][str(packet.relative_to(root))] if "dependencies" in base else qa["sha256"]
    require(digest(packet.read_bytes())==base["sha256"]==receipt, "package digest")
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
    if "dependencies" in base:
        return check_layers(root, base, meta, qa, parts)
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
