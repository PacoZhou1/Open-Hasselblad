"""Verify a local rebuild or its published archive and the pinned parent, offline."""
from pathlib import Path
import json
import subprocess
import sys
import tarfile
import tempfile

from build import BASE, VERSION, WORK, ROOT, PREVIOUS, PARENT_SHA, OUT, parent, sha, sums
from wire import TRANSFORMS, EXTRA


def validate(folder=OUT):
    old, original = parent()
    m = json.loads((folder/'manifest.json').read_text())
    assert m['version'] == VERSION and m['requires'] == m['fallback'] == BASE
    assert m['parent_sha'] == PARENT_SHA and m['firmware'] == old['firmware']
    archive = folder/m['package']
    assert sha(archive.read_bytes()) == m['sha256']
    assert not m['private_map_included']
    with tarfile.open(archive) as tar:
        parts = {}
        for p in tar:
            assert p.isfile() and p.name.startswith('payload/') and '..' not in Path(p.name).parts
            k = p.name[len('payload'):]
            assert k not in parts
            parts[k] = tar.extractfile(p).read()
    assert {k:sha(b) for k,b in parts.items()} == m['files']
    assert sums({'payload'+k:h for k,h in m['files'].items()}) == (folder/'payload.sha').read_text()
    for line in (folder/'tools.sha').read_text().splitlines():
        h,name=line.split('  ',1)
        assert sha((folder/name).read_bytes()) == h, name
    # Resolve all loaded files from the actual incremental chain.
    sys.path.insert(0,str(ROOT/'native-video/product'))
    import check_baseline
    base = json.loads((PREVIOUS/'archive.json').read_text())
    assert base['sha256'] == PARENT_SHA and ROOT/base['release'] == PREVIOUS
    active = check_baseline.check(ROOT, base)
    assert all(p not in active for p in parts), 'candidate overwrites fallback'
    active.update(parts)
    for layer in (old,m):
        assert all(sha(active[p])==h for p,h in layer['runtime'].items())
    assert all(m[k]==old[k] for k in ('session','player','watch','rates'))
    assert m['runtime'] == {**{p:h for p,h in old['runtime'].items() if p not in original},
                            **{p:h for p,h in m['files'].items() if p not in (m['boot'],m['stub'])}}
    boot, stub, sup = (parts[m[k]].decode() for k in ('boot','stub','supervisor'))
    assert m['stub'] in boot and m['supervisor'] in stub and old['boot'] in boot and old['boot'] in stub
    assert m['loader'] in sup and m['session'] in sup and m['files'][m['loader']] in sup
    assert "<<'X2V_FILES'\n"+sums(m['runtime'])+"X2V_FILES\n" in stub
    assert sums(m['runtime']) == (folder/'runtime.sha').read_text()
    changed = {Path(k).name for k in m['files'] if '/gui-startup-' in k and
               parts[k] != original.get(k.replace(VERSION,BASE))}
    assert changed == set(TRANSFORMS) | set(EXTRA)
    for p in ('activate.sh','revert.sh'):
        script = (folder/p).read_text()
        assert old['boot'] in script and m['boot'] in script
    print('PASS: parent, boot, fallback, %d checked runtime files; %d UI changes' %
          (len(m['runtime']),len(changed)))
    return m,parts,changed


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive',action='store_true',help='use the published package, without a local rebuild')
    published = ROOT/'releases'/('x2v-'+VERSION+'-field')
    folder = published if parser.parse_args().archive else OUT
    m,parts,changed=validate(folder)
    if folder != published and published.is_dir():
        for name in ('manifest.json','tools.sha',m['package']):
            assert (folder/name).read_bytes() == (published/name).read_bytes(), 'not reproducible: '+name
    with tempfile.TemporaryDirectory(dir=WORK) as td:
        d=Path(td)
        for k,b in parts.items():
            if '/gui-startup-' not in k: continue
            p=d/k.split('/gui-startup-'+VERSION+'/')[1]
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_bytes(b)
        for name in sorted(changed):
            subprocess.run([Path(sys.executable).parent/'pyside6-qmlcachegen','--only-bytecode',
                            '-o',d/(name+'c'),d/name],check=True)
        for runner in ['product/verify_keys.js','experimental/boot-20261215/test_usb.js']:
            subprocess.run(['node',ROOT/'native-video'/runner,d],check=True)
    print(m['version'], m['sha256'])
