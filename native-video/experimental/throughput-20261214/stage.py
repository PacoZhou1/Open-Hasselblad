"""Offline QA adapter for the 14h release. No boot selector or parent files in archive."""
import re, sys, hashlib, json, subprocess, tarfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
OUT=ROOT/'local-verification/remaining-20261214'
H=ROOT/'local-verification/af-drive-20261214/20261214h'
LIVE='/blackbox/x2v-shutter-20261214h'
TEST='/blackbox/x2v-qa-1214h30/trial'
SRC='/system/lib64/libx2v_quality30_20261212b.so'
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def exact(t,a,b):
    if t.count(a)!=1:raise ValueError(a)
    return t.replace(a,b)
def manifest(files): return ''.join(f'{v}  {k}\n' for k,v in sorted(files.items()))

def prepare():
    m=json.loads((H/'manifest.json').read_text())
    assert m['version']=='20261214h'
    assert m['sha256']=='007e84a1cd9b0c9a3d33f2387d9664efc43e286f2a9097962b9e51d07f0b9840'
    assert sha(H/m['package'])==m['sha256']
    for a in ['session','supervisor']:
        assert sha(H/(a+'.sh'))==m['runtime'][LIVE+'/'+a+'.sh']
    parent=(H/'runtime.sha').read_text()
    assert {l.split()[1]:l.split()[0] for l in parent.splitlines()}==m['runtime']
    out=OUT/'trial'
    out.mkdir(exist_ok=True)
    assert not (out/'staged').exists()
    # Reuse the preflight and device handoff of the installed version.
    qa=(H/'qa_release.sh').read_text()
    for old,new in [('D='+LIVE,'D='+TEST),('R='+LIVE,'R='+TEST),('STUB='+LIVE,'STUB='+TEST)]:
        qa=exact(qa,old,new)
    qa=qa.replace('20261213b','20261214h')
    stub=(H/'launch.sh').read_text().replace(LIVE,TEST)
    supervisor=exact((H/'supervisor.sh').read_text(),'SESSION='+LIVE,'SESSION='+TEST)
    initial={'qa_release.sh':qa,'supervisor.sh':supervisor,'launch.sh':stub,
             'preflight.sh':(H/'preflight.sh').read_text(),'runtime.sha':parent}
    orig=(H/'session.sh').read_text()
    initial['stock.sh']=orig
    libs={}
    for config in ['slot','nrslot','fast4']:
        if config=='fast4':
            d=ROOT/'local-verification/quality-20261214/fast4/30'
        else:d=OUT/config
        j=json.loads((d/'receipt.json').read_text())
        f=d/'quality30.so'
        assert j['sha256']==sha(f) and j['elf_abi_match']
        dest='/system/lib64/libx2v_qah30_'+config+'.so'
        assert dest not in m['runtime']
        libs[config]={'path':dest,'sha':sha(f)}
        initial[config+'.sh']=exact(orig,'LIB='+SRC+'\n    LIB_SHA='+m['runtime'][SRC],
                                  'LIB='+dest+'\n    LIB_SHA='+sha(f))
        (out/(config+'.so')).write_bytes(f.read_bytes())
        # Only use the existing project's isolated QA module slot procedure.
        s=(ROOT/'local-verification/oem-dark-13b-20261213/v2/slot.sh').read_text()
        s=s.replace('20261213b','20261214h')
        for k,v in [('D',TEST),('src',TEST+'/'+config+'.so'),('new',dest),('hex',sha(f))]:
            s,n=re.subn('(?m)^'+k+'=.*$',k+'='+v,s)
            assert n==1
        assert m['runtime'][SRC]+' '+SRC in s
        initial['module-'+config+'.sh']=s
    initial['session.sh']=initial['slot.sh']
    payload=list(initial)+[k+'.so' for k in libs]
    for k,s in initial.items():
        (out/k).write_text(s)
        if k.endswith('.sh'):subprocess.run(['sh','-n',out/k],check=True)
    (out/'tools.sha').write_text(manifest({k:sha(out/k) for k in payload if k!='session.sh'}))
    payload.append('tools.sha')
    # The single mutable selector lives exclusively inside the temporary test folder.
    with tarfile.open(out/'trial.tar','w',format=tarfile.USTAR_FORMAT) as z:
        for k in sorted(payload):z.add(out/k,arcname=k,recursive=False)
    (out/'index.json').write_text(json.dumps(dict(sha=sha(out/'trial.tar'),libs=libs),indent=2)+'\n')
    print(sha(out/'trial.tar')[:12],len(payload),'files')
if __name__=='__main__':prepare()
