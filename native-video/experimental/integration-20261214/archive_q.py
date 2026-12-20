"""Archive the exact tested Q components for a private repeat, no boot file or calibration."""
from pathlib import Path
import tarfile,hashlib,json,io
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
B=ROOT/'local-verification/remaining-20261214'
W=B/'trial-j'
J=B/'20261214j'
T=B/'transition'
VERSION='20261215q'
OUT=B/VERSION
BASE='/blackbox/x2v-shutter-20261214j'
def read(p):return json.loads(p.read_text())
def digest(b):return hashlib.sha256(b).hexdigest()
def receipt(slot):
    path=W/slot
    tar=(path/'qa.tar').read_bytes()
    assert digest(tar)==(path/'staged').read_text().strip()
    with tarfile.open(fileobj=io.BytesIO(tar)) as a:
        s=a.extractfile('runtime.sha').read().decode()
        return {n:h for h,n in [l.split('  ',1) for l in s.splitlines()]}
def collect():
    m=read(J/'manifest.json');q=receipt('turnq');l=receipt('turnl');p=receipt('usbp')
    assert digest((J/m['package']).read_bytes())==m['sha256'] and not m['boot_entry']
    files={}
    def add(name,f,evidence):
        b=f.read_bytes()
        assert name not in files and digest(b)==evidence[name],name
        files[name]=b
    for k in ('session.sh','supervisor.sh'):
        add(BASE+'/turnq/'+k,W/'turnq'/k,q)
    add(BASE+'/af-watch.sh',J/'af-watch.sh',m['files'])
    add(BASE+'/turnl/flat.awk',W/'turnl/flat.awk',l)
    for k in p:
        if k.startswith(BASE+'/usbp/gui-t-20261214p/'):
            add(k,W/k[len(BASE)+1:],p)
    add('/system/lib64/libx2v_gui_motion_20261214p.so',W/'usbp/loader.so',p)
    add('/system/bin/x2v_slot_73f19481',W/'turnl/reserve',l)
    add('/system/bin/x2v_s9state_f09b20cb',T/'reader/x2v_state',l)
    for fps in (24,25):
        add(f'/system/lib64/libx2v_quality{fps}_20261215v.so',W/'turnq'/f'quality{fps}.so',q)
    add('/system/lib64/libx2v_quality30_20261214j.so',B/'integrated/30/quality30.so',m['files'])
    assert all(not any(x in k for x in ('/etc/','supplement','extra-v1','testplay','boot','qa_release','staged')) for k in files)
    assert BASE+'/usbp/gui-t-20261214p/FirstReceipt.js' in files
    return files,m['inherited']

def make():
    a=read(HERE.parent/'transition-20261214/measurements.json')
    names=['q24','q24r','q25','q30']
    for k in names:
        r=a[k];clip,=r['recordings']
        assert r['trial']=='turnq' and r['source_valid'] and r['keys'] and r['af_running']
        assert r['dpc_sample']['mapped']==5133 and clip['continuous'] and clip['missing']==0
        assert clip['recorded']==clip['nr']['filtered']==clip['expected']
        assert clip['timing']['priority_pairs']==clip['expected'] and clip['timing']['gaps']==[]
    files,depends=collect()
    out=io.BytesIO()
    with tarfile.open(fileobj=out,mode='w',format=tarfile.USTAR_FORMAT) as tar:
        for k,v in sorted(files.items()):
            item=tarfile.TarInfo('payload'+k)
            item.size=len(v)
            item.mode=0o755 if k.startswith('/system/bin/') else 0o644
            tar.addfile(item,io.BytesIO(v))
    body=out.getvalue()
    items={k:digest(v) for k,v in files.items()}
    name='x2v-'+VERSION+'-repeat-only.tar'
    desc=dict(version=VERSION,mode='tested components only, not an installer',parent='20261214h',
              firmware='1.3.16.2',boot_entry=False,private_map=False,installed=False,
              player=depends,package=name,sha256=digest(body),files=items,
              observations={k:a[k] for k in names})
    OUT.mkdir(exist_ok=True)
    for k,v in [(name,body),('manifest.json',(json.dumps(desc,indent=2)+'\n').encode())]:
        path=OUT/k
        if path.exists():assert path.read_bytes()==v
        else:path.write_bytes(v)
    with tarfile.open(OUT/name) as tar:
        assert len(tar.getmembers())==len(items)
        assert {p.name[7:]:digest(tar.extractfile(p).read()) for p in tar}==items
    print(VERSION, len(items),len(body),desc['sha256'])
if __name__=='__main__':make()
