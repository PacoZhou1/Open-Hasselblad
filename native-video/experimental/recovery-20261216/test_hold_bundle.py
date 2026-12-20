"""Verify the assembled C9 package and two independent timing histories."""
import tempfile,sys,json
from pathlib import Path
from verify_release import read_version,HERE,E
sys.path.insert(0,str(HERE/'audit-hdr/stream/motion/c8'))
import test_hold as run
name='20261216c9'
meta,files=read_version(name)
pack={Path(k).name:s for k,s in files.items() if k.endswith(('.js','.qml'))}
assert meta['extra']['motion_probe'] and b'fail diagnostic_only' in (E/name/'release/activate.sh').read_bytes()
for k,s in run.payload(True).items():
    assert pack[k]==s,k
app=run.QGuiApplication([])
run.qt.qInstallMessageHandler(run.message)
for label,delay,holds in [('measured',None,(1578,1320)),
    ('stress',[328,49,81,330,56,97,218,54,53,800,82,52,203,69,52],(2110,2290))]:
    with tempfile.TemporaryDirectory(dir=E/name) as d:
        r=run.run(Path(d),True,archive=pack,rhythm=delay,stall=holds)
        r.update(package=meta['sha256'],simulated_commands=True,pause_or_seek_ms=holds)
        (E/name/(label+'.json')).write_text(json.dumps(r,indent=2)+'\n')
