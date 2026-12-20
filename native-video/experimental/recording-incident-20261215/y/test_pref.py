"""Check the packaged preference loop including acknowledgement, failures and retirement.
Uses a private scratch path; never talks to the camera or its settings database."""
import json,os,subprocess,tarfile,tempfile,time,sys
from pathlib import Path

def wait(condition):
    t=time.monotonic()
    while time.monotonic()-t<2:
        if condition():return
        time.sleep(.01)
    raise TimeoutError('no notification within 2s')

def case(root,src,abs_bin,disable):
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        uuid='10000000-aaaa-1111-2222-000000000001'
        owner=str(os.getpid())
        for k,v in [('service.pid',owner),('session','up'),('vot-pref-generation',uuid)]:
            (d/k).write_text(v+'\n')
        helper=d/'commit.sh'
        helper.write_text('''pref_commit_request(){
    echo "$1 $2" >> "$LIVE/log"
    if [ -e "$LIVE/failonce" ]; then rm "$LIVE/failonce";return 1;fi
    return 0
}
''')
        proc=d/'observer'
        if not disable:
            subprocess.run(['cc','-std=c11','-D_GNU_SOURCE','-DQROOT="'+td+'/"','-O2',root.parent/'quiet/wait_pref.c','-o',proc],check=True)
        loop=d/'test.sh'
        loop.write_text(src.replace('/tmp/x2v-live',td).replace(abs_bin,str(proc)))
        env=dict(os.environ,X2V_PREF_HELPER=str(helper),X2V_PREF_PATH=os.environ['PATH'],X2V_PREF_GENERATION=uuid)
        a=d/'vot-pref-ack'
        def ack(id):return a.exists() and a.read_text().strip()==str(id)
        def issue(req):
            tmp=d/'tmp';tmp.write_text(req+'\n');tmp.replace(d/'vot-pref-request')
        child=subprocess.Popen(['sh',loop,owner],env=env)
        try:
            time.sleep(.14)
            assert not a.exists()
            issue('42 arm true')
            wait(lambda:ack(42))
            issue('42 arm false')
            time.sleep(.17)
            (d/'failonce').touch()
            issue('43 cancel false')
            wait(lambda:ack(43))
            (d/'vot-pref-generation').write_text('changed\n')
            assert child.wait(2)==0
            assert (d/'log').read_text().splitlines()==['arm true','cancel false','cancel false']
        finally:
            if child.poll() is None:
                child.terminate()
                child.wait(2)
root=Path(__file__).resolve().parent
package=Path(sys.argv[1])
m=json.loads((package/'manifest.json').read_text())
with tarfile.open(package/m['package']) as arc:
    f,=[x for x in m['files'] if 'preference_daemon_' in x]
    exe,=[x for x in m['files'] if '/x2v_pref_wait_' in x]
    src=arc.extractfile('payload'+f).read().decode()
assert exe in src
for fallback in (False,True):case(root,src,exe,fallback)
print('PASS: new request, deduplication, failed request retry, generation retirement, missing-helper fallback')
