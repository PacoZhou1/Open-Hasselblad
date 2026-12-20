"""Regression against the *emitted* candidate and accepted, recorded Z6 event sequence."""
from next_boot import *
import runpy
def extract(folder):
    r=OUT/'release'
    meta=read(r/'manifest.json')
    assert meta['fallback']==PARENT['version'] and meta['parent_sha']==PARENT['sha256']
    assert meta['sha256']==sha((r/meta['package']).read_bytes())
    with tarfile.open(r/meta['package']) as f:
        for item in f:
            data=f.extractfile(item).read()
            assert sha(data)==meta['files'][item.name[7:]]
            if item.name.startswith('payload'+b.G+'/'):
                dest=folder/item.name[len('payload'+b.G+'/'):]
                assert dest.resolve().is_relative_to(folder.resolve())
                dest.parent.mkdir(exist_ok=True,parents=True)
                dest.write_bytes(data)
def run():
    configure()
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        extract(d)
        subprocess.run(['node',BOOT/'test_usb.js',d],check=True)
        sample=ROOT/'local-verification/boot-20261215/20261215z6/video1-ui.json'
        subprocess.run(['node',HERE/'test_prefetch.js',d,sample],check=True)
    runpy.run_path(str(BOOT/'test_restore.py'),run_name='__main__')
    # The Z6 fixtures set their module to Z6 themselves. Swap only the
    # selection/import, keep the expected outcomes; exercise the early
    # reader and late owner release together under the deployed shell.
    code=(BOOT/'test_window.py').read_text()
    code=one(code,'cold.configure()','')
    code=one(code,'cases=\'ok held','cases=\'ok slowboot held')
    code=one(code,'if [ "$fault" = early ];','if [ "$fault" = early ] || { [ "$fault" = slowboot ] && [ "$clock" -lt 24 ]; };')
    code=code.replace("['ok','late'", "['ok','slowboot','late'")
    code=one(code,'source=source.replace(','''prelude=supervisor[supervisor.index("ready_once() {"):supervisor.index("now; gate_end=")]
source=prelude+"\\nif [ $fault = slowboot ];then clock=12;fi\\n"+source
source=source.replace(''')
    exec(compile(code,str(BOOT/'test_window.py'),'exec'),{'__name__':'__main__'})
    code=one((BOOT/'test_owner.py').read_text(),'edition.configure()','')
    exec(compile(code,str(BOOT/'test_owner.py'),'exec'),{'__name__':'__main__'})
if __name__=='__main__':run()
