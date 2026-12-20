"""Offline byte-for-byte read and lifetime tests, no device transport."""
from pathlib import Path
import json,subprocess,tempfile,sys,hashlib
HERE=Path(__file__).resolve().parent
D=HERE.parents[2]/'local-verification'
def run(tag,san,movie):
    assert tag in ('buffer01','buffer10','buffer11') and san in ('thread','address,undefined')
    base=D/'quality-20261214'/tag
    receipt=json.loads((base/'receipt.json').read_text())
    assert receipt['host_build_only'] and receipt['pair']==(tag[6]=='1') and receipt['cached']==(tag[7]=='1')
    src=base/'src'
    for name,want in receipt['sources'].items():
        assert hashlib.sha256((src/name).read_bytes()).hexdigest()==want,name
    with tempfile.TemporaryDirectory() as tmp:
        test=Path(tmp)/'test'
        subprocess.run(['clang','-std=c11','-D_DARWIN_C_SOURCE','-O1','-g',
            '-DEXPECT_PAIR='+str(int(receipt['pair'])),'-fsanitize='+san,'-fno-sanitize-recover=all',
            '-I',src,HERE/'test_playback_io.c',src/'prr_movr.c',src/'prr_view.c','-o',test],check=True)
        res=subprocess.run([test,movie,tmp],text=True,capture_output=True)
        if res.returncode:
            print(res.stderr[-1200:],file=sys.stderr)
            res.check_returncode()
        print(tag,san,res.stdout.strip())
if __name__=='__main__':
    movie=D/'full50-20261214/ticketics/X2V_PRR_20261214_081856.mov'
    for item in sys.argv[1:] or ['buffer01','buffer10','buffer11']:
        run(item,'thread' if item=='buffer10' else 'address,undefined',movie)
