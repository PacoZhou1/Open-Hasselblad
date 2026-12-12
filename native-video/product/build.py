"""Build a reversible overlay on the exact 09a + r pair. No device operations."""
import hashlib
import json
from pathlib import Path
from tarfile import open as archive
import subprocess
import shutil

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OUT = ROOT / "local-verification/input-menu-20261212/candidate"
GUI = "/blackbox/x2v-native-20261011/gui-tracking-20261118r"
RUNTIME = "/blackbox/x2v-standby-20261209a"
DEVICE = "/blackbox/x2v-input-20261212a"
EDIT = ("main.qml", "X2VMainContent.qml", "ExperimentalMenuEntry.qml", "ExperimentalVideoUi.qml")
def sha(b):
    return hashlib.sha256(b).hexdigest()

def read(version, name, directory, files):
    release = ROOT / "releases" / f"x2v-{version}-{name}"
    meta = json.loads((release / "manifest.json").read_text())
    if meta["version"] != version:
        raise ValueError("unexpected baseline")
    with archive(release / f"x2v-{version}-package.tar") as tar:
        for f in files:
            path = directory + "/" + f
            body = tar.extractfile("payload" + path).read()
            expected = (meta["files"][path]["sha256"] if path in meta["files"]
                        else meta["files"]["payload" + path])
            if sha(body) != expected:
                raise ValueError(path)
            yield path, body

def base():
    return dict([*read("20261118r","shotpreview",GUI,(*EDIT,"BodyKeys.qml","ShutterCounter.js",
                   "X2VLiveViewImage.qml","assets/x2v_experimental.png")),
                 *read("20261209a","standby",RUNTIME,("session.sh","supervisor.sh","af-watch.sh"))])

def build():
    original = base()
    OUT.mkdir(parents=True, exist_ok=True)
    def write(name, data):
        (OUT/name).parent.mkdir(parents=True, exist_ok=True)
        (OUT/name).write_bytes(data)
    for path, body in original.items():
        if path.startswith(GUI + "/"):
            write("gui/" + path[len(GUI)+1:], body)
        else:
            write(Path(path).name, body)
    subprocess.run(["patch","-f","-F","0","-p1","-i",str(HERE/"input.patch")],cwd=OUT,check=True)
    # Run only the candidate session from the temporary supervisor.
    body = (OUT/"supervisor.sh").read_text()
    token = "SESSION=" + RUNTIME + "/session.sh"
    assert body.count(token) == 1
    write("supervisor.sh",body.replace(token, "SESSION="+DEVICE+"/session.sh").encode())
    shutil.copyfile(HERE/"trial.sh", OUT/"trial.sh")
    write("baseline.sha","".join(f"{sha(b)}  {p}\n" for p,b in original.items()).encode())
    deploy = ["gui/"+f for f in EDIT]+["session.sh","supervisor.sh","trial.sh","baseline.sha"]
    write("payload.sha","".join(f"{sha((OUT/p).read_bytes())}  {p}\n" for p in deploy).encode())
    for f in ("session.sh","supervisor.sh","trial.sh"):
        subprocess.run(["sh","-n",str(OUT/f)],check=True)
    return OUT

if __name__ == "__main__":
    print(build())
