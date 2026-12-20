"""Replay source-loss and AF context cases using A1's additional QML dependencies."""
import json
from pathlib import Path
import subprocess
import sys
from build import ROOT, OUT

EXP = ROOT / 'native-video/experimental'
REGRESS = EXP/'drive-hdr-20261217/regress'
sys.path.insert(0, str(REGRESS))
from bundle import bundle, block, functions
from wire import once

def run():
    meta=json.loads((OUT/'manifest.json').read_text())
    files,_ = bundle(OUT/meta['package'])
    gui = files['main.qml']
    tracker = files['VideoTouchTracking.qml']
    # Use the full shipped bodies. Supply the Qt-only defaults missing from
    # the legacy mock; test_exposure.py drives the actual visit controller.
    fragments = dict(
        controller=files['TouchTrackingController.js'],
        change=block(gui,'    onPublishedSourcePidChanged:').split(':',1)[1],
        apply=block(gui,'        function apply(v)'),
        snapshot=functions(tracker,'snapshot finishAbandon'),
        trackerReturn=functions(tracker,'quietReturn'),
        audit=functions(gui,'reconcileAfContext'),
        desired=functions(gui,'desiredAfContext'),
        write=functions(gui,'writeAfContext'),
        pump=functions(gui,'pumpAfContext'))
    fixture=(EXP/'recovery-20261216/audit-af/replay.js').read_text()
    fixture=once(fixture, 'settingsOwned:false,prefId:', 'abandonedPoint:null,clipBusy:false,settingsOwned:false,prefId:')
    fixture=once(fixture, 'reviewSix:clean,', 'observeExposureVisit:clean,reviewSix:clean,')
    src='const fragments='+json.dumps(fragments)+';\n'+fixture+'\n'+(REGRESS/'context.js').read_text()
    proc=subprocess.run(['node'],input=src,text=True,capture_output=True,timeout=10)
    if proc.returncode: raise RuntimeError(proc.stderr[-1600:])
    legacy,io=map(json.loads,proc.stdout.strip().splitlines())
    print('PASS: AF and preference mock',str(legacy)[:135],str(io)[:125])

if __name__=='__main__':
    run()
