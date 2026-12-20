"""Replay real release QML and JS with local mocked receipts. No I/O to a camera."""
from pathlib import Path
import json
import subprocess
import sys
import tarfile

import fence

ROOT = Path(__file__).resolve().parents[4]
PKG = ROOT / 'local-verification/recovery-20261216'


def block(s, line):
    indent = line[:len(line)-len(line.lstrip())]
    start = s.index(line)
    return s[start:s.index('\n'+indent+'}', start)+len(indent)+2]


def get_release(name):
    package = PKG/name/'release'/('x2v-'+name+'-package.tar')
    with tarfile.open(package) as tar:
        return {Path(m.name).name:tar.extractfile(m).read().decode()
                for m in tar if m.isfile() and m.name.endswith(('.qml','.js'))}


def exercise(version, patched):
    files = get_release(version)
    gui = files['main.qml']
    tr = files['VideoTouchTracking.qml']
    if patched:
        gui = fence.main(gui)
        tr = fence.tracker(tr)
    functions = dict(
        controller=files['TouchTrackingController.js'],
        change=block(gui,'    onPublishedSourcePidChanged:').split(':',1)[1],
        apply=block(gui,'        function apply(v)'),
        snapshot=block(tr,'    function snapshot()'),
        trackerReturn=block(tr,'    function quietReturn('),
        audit=block(gui,'    function reconcileAfContext()'),
        desired=block(gui,'    function desiredAfContext()'),
        write=block(gui,'    function writeAfContext()'))
    harness=Path(__file__).with_name('replay.js').read_text()
    js='const fragments='+json.dumps(functions)+';\n'+harness
    run=subprocess.run(['node'],input=js,capture_output=True,text=True,timeout=5)
    if run.returncode:
        raise ValueError(run.stderr[-1600:])
    return json.loads(run.stdout)


if __name__=='__main__':
    for version in sys.argv[1:] or ['20261216a4']:
        before=exercise(version,False)
        result=dict(version=version,package=before)
        if 'afLastPositiveSourcePid' not in get_release(version)['main.qml']:
            result['proposed']=exercise(version,True)
        print(json.dumps(result,indent=2))
