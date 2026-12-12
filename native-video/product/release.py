"""Package the reviewed GUI and session together; no camera I/O."""
from build import HERE, ROOT, OUT, EDIT, GUI, RUNTIME, DEVICE, base, read, sha, build
from io import BytesIO
import json
import tarfile

VERSION = "20261212a"
RELEASE = ROOT / "releases" / ("x2v-" + VERSION + "-input")
NEWGUI = GUI.replace("20261118r", VERSION)
RUN = "/blackbox/x2v-input-release-" + VERSION
LIB = "/system/lib64/libx2v_gui_motion_20261118r.so"
ETC = "/system/etc/x2v"

def once(data, old, new):
    if data.count(old) != 1:
        raise ValueError(old)
    return data.replace(old, new)

def package():
    build()
    RELEASE.mkdir(parents=True,exist_ok=True)
    archive = ROOT / "releases/x2v-20261118r-shotpreview"
    index = json.loads((archive/"manifest.json").read_text())["files"]
    payload = {k.replace(GUI,NEWGUI): b for k,b in read("20261118r", "shotpreview",GUI,
        [p[len(GUI)+1:] for p in index if p.startswith(GUI+"/")])}
    for name in EDIT:
        payload[NEWGUI+"/"+name]=(OUT/"gui"/name).read_bytes()
    # The r packager uses one fixed-width UTF-16 QML resource path. No change
    # to executable logic; old loader and GUI must continue to work as a pair.
    loader = dict(read("20261118r","shotpreview","/system/lib64",[LIB.split("/")[-1]]))[LIB]
    a,b=(s.split("/")[-1].encode("utf-16-le") for s in (GUI,NEWGUI))
    if len(a)!=len(b): raise ValueError("not a fixed width name")
    changed=once(loader,a,b)
    assert once(changed,b,a)==loader
    newlib=LIB.replace("20261118r",VERSION)
    payload[newlib]=changed
    sup=once((OUT/"supervisor.sh").read_text(),DEVICE,RUN)
    sup=once(once(sup,LIB,newlib),sha(loader),sha(changed))
    sup=once(sup,"gui-tracking-20261118r","gui-tracking-"+VERSION)
    payload[RUN+"/supervisor.sh"]=sup.encode()
    payload[RUN+"/session.sh"]=once((OUT/"session.sh").read_text(),RUNTIME,RUN).encode()
    payload[RUN+"/af-watch.sh"]=(OUT/"af-watch.sh").read_bytes()
    stub=ETC+"/x2v_video_supervisor_"+VERSION+".sh"
    checklines="".join(f"{sha(data)}  {path}\n" for path,data in sorted(payload.items()))
    payload[stub]=("""#!/system/bin/sh
# Refuse a mixture of GUI, input policy and session versions.
if ! sha256sum -c - >/dev/null 2>&1 <<'X2V_FILES'
"""+checklines+"""X2V_FILES
then
    exec /system/bin/sh /system/etc/x2v/x2v_video_supervisor_20261209a.sh
fi
exec /system/bin/sh """ + RUN + "/supervisor.sh\n").encode()
    boot=ETC+"/x2v_product_boot_"+VERSION+".sh"
    src=ETC+"/x2v_product_boot_20261209a.sh"
    oldboot=dict(read("20261209a","standby",ETC,[src.split("/")[-1]]))[src]
    payload[boot]=once(oldboot,b"20261209a",VERSION.encode())
    hashes={p:sha(b) for p,b in sorted(payload.items())}
    (RELEASE/"manifest.json").write_text(json.dumps(dict(version=VERSION,requires="20261209a",
         files=hashes,boot=boot,supervisor=RUN+"/supervisor.sh",loader=newlib,
         fallback=src),indent=2)+"\n")
    (RELEASE/"payload.sha").write_text("".join(f"{h}  payload{p}\n" for p,h in hashes.items()))
    tar=RELEASE/f"x2v-{VERSION}-package.tar"
    with tarfile.open(tar,"w",format=tarfile.USTAR_FORMAT) as package:
        for name,data in sorted(payload.items()):
            info=tarfile.TarInfo("payload"+name)
            info.mode=0o755 if name.endswith(".sh") else 0o644
            info.size=len(data)
            package.addfile(info,BytesIO(data))
    print(VERSION,len(hashes),sha(tar.read_bytes()))

if __name__=="__main__": package()
