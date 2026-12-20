"""Run the previously reviewed paired QML fixture with no extra SDR payload."""
from tight import HERE,WORK,accept_tight
from pathlib import Path
import sys,os,tempfile,json
os.environ['TMPDIR']=str(WORK)
sys.path.insert(0,str(HERE.parents[2]/'audit-hdr/stream'))
import test_b5 as suite
suite.OUT=WORK
prior=suite.adapter
stage=suite.stage
def pair_only(tmp):
    values=stage(tmp)
    for x in values:
        x['sdr']=''
        x['sdrVia']='B5'
    for p in (tmp/'material').glob('sdr-*.ppm'):p.unlink()
    return values
suite.stage=pair_only
suite.adapter=lambda:accept_tight(prior())
app=suite.QGuiApplication([])
with tempfile.TemporaryDirectory(dir=WORK)as d:
    suite.check(Path(d))
report=json.loads((WORK/'b5-state.json').read_text())
assert sorted(report['acks'])==list(range(1,9))
