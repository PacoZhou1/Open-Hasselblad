"""Single delta from Y: use inline printing in the existing supervisor PRR job.
Same ownership, AF, direct-write and rollback behavior. No Bluetooth changes.
"""
import sys,tarfile,json,tempfile
from pathlib import Path
HERE=Path(__file__).resolve().parent
sys.path[:0]=[str(HERE.parent/x) for x in ('y','stop')]
import package_y as y
from inline import edit,supervisor
V='20261215z'
Y=y.V
REF=y.OUT/'release'
OUT=y.OUT.parent/'z'
G=y.G.replace(Y,V)
D=y.D.replace(Y,V)
def payload():
    files,m=y.payload()
    k=m['supervisor']
    ref=supervisor().replace('x2v-shutter-'+Y,'x2v-shutter-'+V)
    ref=ref.replace('gui-tracking-'+Y,'gui-tracking-'+V)
    # Rebase only the loader name and checksum. Every other byte must match
    # the on-camera Y control path before applying the six exact replacements.
    prev=json.loads((REF/'manifest.json').read_text())
    ref=ref.replace(prev['loader'],m['loader']).replace(prev['files'][prev['loader']],m['files'][m['loader']])
    assert ref.encode()==files[k]
    files[k]=edit(ref).encode()
    h=y.sha(files[k])
    files[m['stub']]=y.one(files[m['stub']],m['files'][k].encode(),h.encode())
    m['files'][k]=m['runtime'][k]=h
    m['files'][m['stub']]=y.sha(files[m['stub']])
    return files,m
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    # Keep the existing executable byte-identical, including its absolute path.
    p=json.loads((REF/'manifest.json').read_text())
    with tarfile.open(REF/p['package']) as a:
        image=a.extractfile('payload'+y.WAIT).read()
    assert y.sha(image)==p['files'][y.WAIT]
    (OUT/'wait_pref').write_bytes(image)
    y.V=V;y.G=G;y.D=D;y.F=D+'/x2v_vot_preference_daemon_20261113f_z.sh'
    y.OUT=OUT
    pkg=y.pkg
    pkg.OUT=OUT/'release';pkg.B=OUT;pkg.V=V;pkg.G=G
    pkg.payload=payload;pkg.installers=y.installers
    with tempfile.TemporaryDirectory() as tmp:
        pkg.HERE=Path(tmp)
        for name in ('revert.sh','rates.sh'):
            t=(REF/name).read_text().replace(Y,V)
            (pkg.HERE/name).write_text(t)
        pkg.build()
if __name__=='__main__':main()
