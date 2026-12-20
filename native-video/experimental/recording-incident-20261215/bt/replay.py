"""Local-only replay against an extracted Y GUI. Never stages to a camera."""
from pathlib import Path
import hashlib,tarfile,subprocess,json,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
Y=ROOT/'local-verification/recording-incident-20261215/y'
def adapted(d):
    m=json.loads((Y/'release/manifest.json').read_text())
    assert m['version']=='20261215y'
    path=Y/'release'/m['package']
    assert hashlib.sha256(path.read_bytes()).hexdigest()==m['sha256']
    with tarfile.open(path) as a:
        for n in a:
            if '/gui-tracking-20261215y/' not in n.name:continue
            tail=n.name.partition('/gui-tracking-20261215y/')[2]
            p=d/tail
            assert p.resolve().is_relative_to(d.resolve()) and n.isfile()
            p.parent.mkdir(exist_ok=True,parents=True)
            p.write_bytes(a.extractfile(n).read())
    f=d/'main.qml'
    src=f.read_text()
    substitutions=[('import "FirstReceipt.js" as FirstReceipt','import "BtReturn.js" as BtReturn\n'),
        ('    property string lastStockState:',(HERE/'return.inc.qml').read_text()),
        ('            root.lastStockState = s;', '            root.observeBtPage(root.lastStockState, s);\n')]
    for key,new in substitutions:
        assert src.count(key)==1
        src=src.replace(key,new+key)
    f.write_text(src)
    (d/'BtReturn.js').write_bytes((HERE/'BtReturn.js').read_bytes())
    subprocess.run([ROOT/'.venv/bin/pyside6-qmlformat',f],check=True,stdout=subprocess.DEVNULL)
    subprocess.run(['node',ROOT/'native-video/product/verify_keys.js',d],check=True)
def run():
    a=json.loads((Y/'pending-ui.json').read_text())
    edges=[e for e in a['events'] if e['e']=='stock_state'][-3:]
    assert [k['d']['state'] for k in edges]==['liveview','bt_connection_request','control_screen']
    delay=edges[2]['t']-edges[1]['t']
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        adapted(d)
        r=subprocess.run(['node',HERE/'exercise.js',d,str(delay)],text=True,check=True,capture_output=True)
        v=json.loads(r.stdout)
        v.update(scope="Offline. Real stock page order and delay only; key readiness, focus and competing actions simulated. Not installed.",prompt_ms=delay)
        print(v)
        (HERE/'replay.json').write_text(json.dumps(v,indent=2)+'\n')
if __name__=='__main__':run()
