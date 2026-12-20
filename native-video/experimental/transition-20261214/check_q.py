"""Re-test shipped bytes of the Q supervisor, not a re-created approximation."""
from pathlib import Path
import hashlib,json,sys,tarfile,subprocess
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
B=ROOT/'local-verification/remaining-20261214/20261215q'
sys.path.insert(0,str(HERE.parent/'record-response-20261214/latency'))
from verify_job import simulate

def run():
    m=json.loads((B/'manifest.json').read_text())
    assert not m['installed'] and not m['boot_entry'] and not m['private_map']
    tar=B/m['package']
    h=lambda d:hashlib.sha256(d).hexdigest()
    assert h(tar.read_bytes())==m['sha256']
    with tarfile.open(tar) as f:
        assert len(f.getmembers())==len(m['files'])
        content={e.name[7:]:f.extractfile(e).read() for e in f if e.isfile() and e.name.startswith('payload/')}
        assert {k:h(v) for k,v in content.items()}==m['files']
    get=lambda suffix:next(v for k,v in content.items() if k.endswith(suffix))
    s=get('/supervisor.sh').decode()
    assert get('/FirstReceipt.js')==(HERE/'FirstReceipt.js').read_bytes()
    subprocess.run(['node',HERE/'test_receipt.js'],check=True)
    for f in ('/supervisor.sh','/session.sh'):
        subprocess.run(['sh','-n'],input=get(f),check=True)
    simulate(parallel=True,candidate=s)
    print('PASS actual archive',m['version'],len(content),'payloads; +7 invalid typed replies; seq/owner/clip saved')
if __name__=='__main__':run()
