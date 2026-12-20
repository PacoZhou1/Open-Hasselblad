"""Replay D2 code, using the original A6 immutable harness as a fixture."""
import json
import subprocess
from bundle import HERE, block, functions, digest


def run(files):
    gui = files['main.qml']
    tr = files['VideoTouchTracking.qml']
    fragments = dict(
        controller=files['TouchTrackingController.js'],
        change=block(gui,'    onPublishedSourcePidChanged:').split(':',1)[1],
        apply=block(gui,'        function apply(v)'),
        snapshot=functions(tr,'snapshot'),
        trackerReturn=functions(tr,'quietReturn'),
        audit=functions(gui,'reconcileAfContext'),
        desired=functions(gui,'desiredAfContext'),
        write=functions(gui,'writeAfContext'),
        pump=functions(gui,'pumpAfContext'))
    prior = HERE.parents[1]/'recovery-20261216/audit-af/replay.js'
    code = 'const fragments='+json.dumps(fragments)+';\n'+prior.read_text()+'\n'+(HERE/'context.js').read_text()
    proc = subprocess.run(['node'], input=code, text=True, capture_output=True,timeout=5)
    if proc.returncode:
        raise RuntimeError(proc.stderr[-2000:])
    legacy, io = map(json.loads, proc.stdout.strip().splitlines())
    return dict(fixture_sha256=digest(prior.read_bytes()), previous_cases=legacy, request_io=io)
