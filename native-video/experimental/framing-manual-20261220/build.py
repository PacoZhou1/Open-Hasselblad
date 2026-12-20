"""Build only the A1 GUI delta. Uses the on-disk parent receipt, never a camera."""
from pathlib import Path
from io import BytesIO
import hashlib
import json
import subprocess
import tarfile

from wire import HERE, TRANSFORMS, EXTRA, once

ROOT = HERE.parents[2]
BASE, VERSION = '20261219a1', '20261220a2'
PREVIOUS = ROOT/'releases'/('x2v-'+BASE+'-field')
WORK = ROOT/'local-verification'/HERE.name
OUT = WORK/'release'
SHELL = ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
PARENT_SHA = '63bb44ed06922bc34ddda0b4f1ae90b569382c7eea59cbb87b45ae04b54c4c3a'


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def sums(entries):
    return ''.join(digest+'  '+p+'\n' for p,digest in sorted(entries.items()))


def rename(s):
    return s.replace(BASE, VERSION)


def parent():
    m = json.loads((PREVIOUS/'manifest.json').read_text())
    archive = PREVIOUS/m['package']
    assert m['version'] == BASE and m['sha256'] == sha(archive.read_bytes()) == PARENT_SHA
    with tarfile.open(archive) as package:
        parts = {p:package.extractfile('payload'+p).read() for p in m['files']}
    assert {k:sha(b) for k,b in parts.items()} == m['files']
    return m, parts


def build():
    old, origin = parent()
    gui = next(p.rsplit('/',1)[0] for p in origin if p.endswith('/main.qml'))
    assert len(gui) == len(rename(gui)) and BASE in gui
    paths = {k:rename(old[k]) for k in ('loader','supervisor','boot','stub')}
    new = {rename(p):b for p,b in origin.items() if p.startswith(gui+'/')}
    for name, transform in TRANSFORMS.items():
        p = rename(gui)+'/'+name
        new[p] = transform(new[p].decode()).encode()
    for name in EXTRA:
        p = rename(gui)+'/'+name
        assert p not in new
        new[p] = (HERE/name).read_bytes()

    # Redirect only the X2V resource path. Do not rebase A7 session/receiver paths.
    loader = origin[old['loader']]
    newlib = once(loader,gui.encode('utf-16le'),rename(gui).encode('utf-16le'))
    new[paths['loader']] = newlib
    supervisor = rename(origin[old['supervisor']].decode())
    new[paths['supervisor']] = once(supervisor,sha(loader),sha(newlib)).encode()
    run = {p:h for p,h in old['runtime'].items()
           if not p.startswith(gui+'/') and p not in (old['loader'],old['supervisor'])}
    run.update({p:sha(b) for p,b in new.items()})
    # The former fallback's code continues to live under A7, including the
    # photo/video handover. Only redirect the boot/revert chain to A1.
    def promote(src):
        return rename(src).replace(old['fallback'], BASE)

    boot = promote(origin[old['boot']].decode())
    assert boot.count(old['boot']) == 2 and paths['stub'] in boot
    new[paths['boot']] = boot.encode()
    stub = origin[old['stub']].decode().split("<<'X2V_FILES'\n")[0] + "<<'X2V_FILES'\n" + sums(run)
    stub += 'X2V_FILES\nthen\n    exec /system/bin/sh '+old['boot']+'\nfi\n'
    stub += 'exec /system/bin/sh '+paths['supervisor']+'\n'
    new[paths['stub']] = stub.encode()
    tools = {f:promote((PREVIOUS/f).read_text()).encode() for f in ('activate.sh','revert.sh')}
    for p,b in {**new,**tools}.items():
        if p.endswith('.sh'):
            subprocess.run([str(SHELL) if SHELL.is_file() else 'sh','-n'],input=b,check=True)
    OUT.mkdir(exist_ok=True,parents=True)
    package = 'x2v-'+VERSION+'-package.tar'
    with tarfile.open(OUT/package,'w',format=tarfile.USTAR_FORMAT) as t:
        for p,b in sorted(new.items()):
            e = tarfile.TarInfo('payload'+p)
            e.mode = 0o755 if p.endswith(('.sh','.so')) else 0o644
            e.size = len(b)
            t.addfile(e,BytesIO(b))
    m = dict(old, **paths, version=VERSION, requires=BASE, fallback=BASE, package=package,
             parent_sha=PARENT_SHA, runtime=run, files={p:sha(b)for p,b in new.items()},
             sha256=sha((OUT/package).read_bytes()))
    m['extra'] = dict(old['extra'], predecessor_sha=PARENT_SHA, change='viewfinder-framing-and-video-manual-iso',
                      gui_delta=True, preview_framing=True, manual_on_entry=True, manual_iso_on_entry=True)
    tools.update({'runtime.sha':sums(run).encode(),
                  'payload.sha':sums({'payload'+p:h for p,h in m['files'].items()}).encode(),
                  'manifest.json':(json.dumps(m,indent=2)+'\n').encode()})
    for f,b in tools.items():
        (OUT/f).write_bytes(b)
    (OUT/'tools.sha').write_text(sums({f:sha(b) for f,b in tools.items()}))
    print(VERSION,m['sha256'],len(new),'packaged,',len(run),'runtime')


if __name__ == '__main__':
    build()
