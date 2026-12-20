"""Read-only D2/C9 provenance; keep all scratch paths local to the new trial."""
import hashlib, json, os, tarfile
from pathlib import Path
import guard

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
LOCAL = ROOT/'local-verification'
OUT = LOCAL/'drive-hdr-20261217/playback'
OLD = LOCAL/'recovery-20261216'
REC = HERE.parents[1]/'recovery-20261216'
PAIR = OLD/'audit-play/hdr-output/motion-hdr'
SOURCE = REC/'audit-play/hdr-output/motion-hdr'
OUT.mkdir(parents=True,exist_ok=True)
os.environ.update(TMPDIR=str(OUT),CLANG_MODULE_CACHE_PATH=str(OUT/'modules'),
    QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QML_XHR_ALLOW_FILE_READ='1',
    QML_DISABLE_DISK_CACHE='1',QML_XHR_ALLOW_FILE_WRITE='0')


def sha(blob):
    return hashlib.sha256(blob).hexdigest()


def archive(folder, pin):
    m=json.loads((folder/'manifest.json').read_text())
    package=folder/m['package']
    assert sha(package.read_bytes())==pin==m['sha256']
    with tarfile.open(package) as ar:
        files={p.name[7:]:ar.extractfile(p).read() for p in ar if p.isfile()}
    assert {name:sha(x) for name,x in files.items()}==m['files']
    return m,{Path(k).name:v for k,v in files.items() if k.endswith(('.qml','.js'))}


d2, field = archive(ROOT/'releases/x2v-20261216d2-field',
        '90b7775fa1c54109d0e4af73878b26c987c85aed2729627570e24861297612b1')
c9, raw = archive(OLD/'20261216c9/release',
        '566fd4ef139b111ad5ff19a6cf9038404d60fb074d65fbdaf20e471d8593477d')
assert c9['extra']['motion_probe'] and 'C2Surface.qml' not in field
assert 'fail diagnostic_only' in (OLD/'20261216c9/release/activate.sh').read_text()
assert field['PlaybackSession.qml']==raw['PlaybackSession.qml']
assert guard.apply(field)==field and guard.apply(raw)==raw
patch = guard.apply(raw,trial=True)
pins = dict(field=d2['sha256'],trial=c9['sha256'],inputs=guard.PINS,
            outputs={k:sha(patch[k]) for k in guard.PINS})
assert set(guard.PINS)=={k for k in raw if patch[k]!=raw[k]}

