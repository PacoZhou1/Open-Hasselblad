"""Exercise the hint as a standalone QML-only delta against installed 14h."""
import difflib
from pathlib import Path
import subprocess
import sys
import tempfile

from candidate import GUI, OLD, OUT, ROOT, HERE, read, hint_only


def main():
    _, data = read()
    originals = {Path(k).name: b.decode() for k,b in data.items()
                 if k.startswith(GUI+OLD+'/') and k.endswith(('.qml','.js'))}
    changed = hint_only(originals.copy())
    names = sorted(k for k in originals if changed[k] != originals[k])
    assert names == ['VideoTouchTracking.qml','X2VLiveViewImage.qml','main.qml']
    diff = []
    with tempfile.TemporaryDirectory() as tmp:
        ui=Path(tmp)/'ui'
        ui.mkdir()
        for k, src in changed.items():
            (ui/k).write_text(src)
            if k not in names: continue
            subprocess.run([Path(sys.executable).with_name('pyside6-qmlformat'),ui/k],
                           stdout=subprocess.DEVNULL, check=True)
            diff.extend(difflib.unified_diff(originals[k].splitlines(True),src.splitlines(True),
                                            'a/'+k,'b/'+k))
        assert not any(line.startswith('-') and not line.startswith('--- ') for line in diff)
        subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',ui],check=True)
        subprocess.run([sys.executable,'-B',HERE.parent/'af-drive-20261214/test_touch.py',tmp],check=True)
    OUT.parent.mkdir(exist_ok=True,parents=True)
    (OUT.parent/'hint-only.patch').write_text(''.join(diff))
    print("PASS 14h hint: additions only, 3 QML files; no time, AF, or session changes.")


if __name__=='__main__':main()
