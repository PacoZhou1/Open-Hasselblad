#!/usr/bin/env python3
"""Generate the temporary q repair from accepted sources and the recovery patch."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE / 'input'))
import prepare as inputs

if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('output', type=Path)
    out = ap.parse_args().output.resolve()
    inputs.build(out)
    r = HERE / 'recovery'
    old = (inputs.GUI / 'main.qml').read_text()
    new = (r / 'candidate/main.qml').read_text()
    # Only the actual observe method changes in the recovery version.
    def observe(s):
        at = s.index('        function observe(v) {')
        return s[at:s.index('\n    }\n    Timer { interval:250;', at)]
    m = out / 'gui/main.qml'
    m.write_text(inputs.replace_once(m.read_text(), observe(old), observe(new)))
    (out / 'supervisor_q.sh').write_bytes((r / 'candidate/supervisor_q.sh').read_bytes())
    (out / 'gui/ModeTransitionGate.js').write_bytes((r / 'candidate/ModeTransitionGate.js').read_bytes())
    for n in ('session_q.sh', 'supervisor_q.sh'):
        subprocess.run(['sh', '-n', str(out/n)], check=True)
    names = ('session_q.sh', 'supervisor_q.sh', 'gui/main.qml',
             'gui/X2VLiveViewImage.qml', 'gui/ModeTransitionGate.js')
    (out/'manifest.json').write_text(json.dumps({
        'scope':'temporary half-press and recovery repair against 20261117q',
        'files':{n: hashlib.sha256((out/n).read_bytes()).hexdigest() for n in names}
    },indent=2)+'\n')
