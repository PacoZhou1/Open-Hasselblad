"""Bench transform only; use the same graph and AF validators. No session dispatch."""
from ui_stage import HERE,ROOT,WORK,Path,one
import sys,json,hashlib,subprocess,tarfile
def combine(s):
    graph='    ep_mask=0 ep_group= ep_live= ep_transport= ep_crop='
    s=one(s,graph,'    entry_parse_graph\n}\nentry_parse_graph() {\n'+graph)
    s=one(s,'        if entry_read;then','        if joint_snapshot_once "$1";then')
    s=one(s,'entry_idle() {',(HERE/'joint_entry.inc').read_text()+'\nentry_idle() {')
    s=one(s,'    ep_seen=0\n    while IFS=', '    entry_parse_intent\n}\nentry_parse_intent() {\n    ep_seen=0\n    while IFS=')
    s=one(s,'    if ! entry_intent_read initial; then', '''    ep_need=255
    if joint_consume;then
        log s9_joint_snapshot
    elif ! entry_intent_read initial; then''')
    return s
def script():
    d=WORK.parent/'20261215z8/release'
    m=json.loads((d/'manifest.json').read_text())
    assert hashlib.sha256((d/m['package']).read_bytes()).hexdigest()==m['sha256']
    with tarfile.open(d/m['package'])as archive:
        return archive.extractfile('payload'+m['session']).read().decode()
def mk(source):
    return subprocess.run([ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh','-n'],input=source,text=True,check=True)
if __name__=='__main__':
    new=combine(script())
    mk(new)
    out=WORK/'switch'
    out.mkdir(exist_ok=True)
    (out/'session-test-only.sh').write_text(new)
    print('dry run',len(new))
