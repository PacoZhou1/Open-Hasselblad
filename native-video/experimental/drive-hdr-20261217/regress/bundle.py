"""Read-only package access. Never execute a packaged program."""
from pathlib import Path
import hashlib
import json
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT / 'local-verification/drive-hdr-20261217/regress'
SAVED = ROOT / 'local-verification/recovery-20261216/device'
D2 = SAVED / '20261216d2'
REF = ROOT / 'releases/x2v-20261216d2-field/x2v-20261216d2-package.tar'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def bundle(path):
    path = Path(path).resolve()
    manifest = json.loads(path.with_name('manifest.json').read_text())
    if digest(path.read_bytes()) != manifest['sha256']:
        raise ValueError("package digest mismatch")
    files, hashes = {}, {}
    with tarfile.open(path) as archive:
        for member in archive:
            if member.isdir():
                continue
            if not member.isfile() or not member.name.startswith('payload/') or '..' in Path(member.name).parts:
                raise ValueError(member.name)
            key = member.name[len('payload'):]
            name = Path(key).name
            if name in files or key in hashes:
                raise ValueError('duplicate package member ' + name)
            data = archive.extractfile(member).read()
            hashes[key] = digest(data)
            files[name] = data.decode() if name.endswith(('.qml', '.js', '.sh')) else data
    if hashes != manifest['files']:
        raise ValueError('payload digest mismatch')
    return files, dict(version=manifest['version'], sha256=manifest['sha256'], files=len(files))


def block(source, needle):
    prefix = needle[:len(needle)-len(needle.lstrip())]
    begin = source.index(needle)
    end = source.index('\n'+prefix+'}', begin) + len(prefix)+2
    return source[begin:end]


def functions(source, names):
    return '\n'.join(block(source, '    function '+name+'(') for name in names.split())
