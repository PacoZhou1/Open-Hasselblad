"""Validate an actual release from its .tar path; results never replace an existing run."""
import argparse
import json
import os
import tempfile
from pathlib import Path

os.environ.update(QT_QPA_PLATFORM='offscreen',QT_QUICK_BACKEND='software',QML_DISABLE_DISK_CACHE='1',
                  QML_XHR_ALLOW_FILE_READ='1',QML_XHR_ALLOW_FILE_WRITE='1')
from PySide6.QtCore import qVersion
from PySide6.QtGui import QGuiApplication
from bundle import OUT, REF, bundle, digest
import af
import exposure_edges
import hist
import ibis
import preference
import receipts
import scrub
import watch


def apply(files,transforms):
    changed={}
    for name,fn in transforms.items():
        files[name]=fn(files[name])
        changed[name]=digest(files[name].encode())
    return changed


def main():
    args=argparse.ArgumentParser(description=__doc__)
    args.add_argument('tar',type=Path)
    args.add_argument('--preview',action='store_true',help='apply the two optional D2 transforms in memory')
    args.add_argument('--baseline',action='store_true',help='allow only the known D2 issues, pinned to the original D2 package')
    args.add_argument('--name',default='',help='single new output directory name')
    ns=args.parse_args()
    if not __debug__: raise RuntimeError('Assertions must be enabled')
    files,meta=bundle(ns.tar)
    if ns.baseline:
        assert not ns.preview and meta==bundle(REF)[1]
    OUT.mkdir(parents=True,exist_ok=True)
    if ns.name:
        assert ns.name not in ('.','..') and Path(ns.name).name==ns.name
        proof=OUT/ns.name
        proof.mkdir()
    else:
        proof=Path(tempfile.mkdtemp(prefix=meta['version']+'-',dir=OUT))
    result=dict(scope='Host Qt offscreen, simulated AF I/O, archived D2 observations only. No camera.',
                package=meta,kind='D2 reference' if ns.baseline else 'in-memory candidate' if ns.preview else 'package',
                qt=qVersion(),overrides={})
    if ns.preview:
        result['overrides']=apply(files,{**receipts.TRANSFORMS,**exposure_edges.TRANSFORMS})
    app=QGuiApplication([])
    if app.platformName()!='offscreen': raise RuntimeError(app.platformName())
    result['af']=af.run(files)
    result['archived_D2']=ibis.old_samples()
    result['motion_dependencies']=ibis.linked(files)
    with tempfile.TemporaryDirectory(dir=OUT) as td:
        tmp=Path(td)
        result['af_watch_route']=watch.run(files,tmp)
        result['af_preference']=preference.run(files,tmp)
        result['ibis']=ibis.settings(files,tmp)
        result['histogram']=hist.run(files,tmp,proof)
        result['playback']=scrub.run(files,tmp)
    findings=[]
    for key in ('dropped_put','same_pid_returns'):
        row=result['af_preference'][key]
        if not (row['accepted']==1 and row['request_preserved'] and not row['pending']):
            findings.append(key)
    if result['af_preference']['changed_pid']['pending']: findings.append('changed_pid')
    for key in ('same_pid_gap','new_pid'):
        if result['af']['request_io'][key]['cached_on_reply']!='': findings.append('stale_context_'+key)
    h=result['histogram']
    if h['rendered']['bin255']['right_px'] or h['rendered']['bin254']['right_px']:
        findings.append('near_white_in_last_column')
    result['findings']=findings
    report=proof/'result.json'
    report.write_text(json.dumps(result,indent=2,ensure_ascii=False)+'\n')
    print(report)
    if ns.baseline:
        assert findings==['dropped_put','same_pid_returns','changed_pid','stale_context_same_pid_gap',
                          'stale_context_new_pid','near_white_in_last_column'],findings
        print('REPRODUCED known D2 findings:',*findings)
    else:
        assert not findings,findings
        print('PASS',result['kind'],meta['version'],meta['sha256'])


if __name__=='__main__':
    main()
