"""Transform the signed-off Q sources only. No control objects opened."""
from pathlib import Path
import hashlib,json,sys,tarfile
N=Path(__file__).resolve().parent
ROOT=N.parents[2]
Q=ROOT/'releases/x2v-20261215q-controls'
sys.path.insert(0,str(N.parent/'install-20261215q'))
from receipt_clock import adapt,one
def sha(b):return hashlib.sha256(b).hexdigest()
def source():
    m=json.loads((Q/'manifest.json').read_text())
    assert sha((Q/m['package']).read_bytes())==m['sha256']=='0b867a98940ed1696ca8582c90a084b27509868a8063333cfbaf2cb32f5e7d73'
    with tarfile.open(Q/m['package']) as arc:
        data={p.name[7:]:arc.extractfile(p).read() for p in arc}
    assert {k:sha(v) for k,v in data.items()}==m['files']
    return m,data

def watcher(s):
    a=s.index('watch_route() {')
    b=s.index('afc_available() {',a)
    s=s[:a]+(N/'route.inc').read_text()+s[b:]
    s=one(s,'wr_invalid=0\nwr_other_at=0','wr_other_at=0')
    s=one(s,'2>/dev/null) || wr_view=', '2>/dev/null);wr_rc=$?')
    s=one(s,'watch_route "$wr_view" || { [ "$?" -eq 2 ] || break; }',
            'watch_route "$wr_view" "$wr_rc" || { [ "$?" -eq 2 ] || break; sleep .3;continue; }')
    s=one(s,'    parse_status "$values"', '    wr_rc=$?\n    parse_status "$values"')
    s=one(s,'watch_route "$values" ||','watch_route "$values" "$wr_rc" ||')
    a=s.index('    if [ -z "$mode" ]')
    b=s.index('    query_failures=0',a)
    s=s[:a]+'''    if [ "$wr_incomplete" = 1 ] || [ -z "$mode" ] || [ -z "$active" ] || [ -z "$exposure" ] || [ -z "$busy" ]; then
        query_failures=$((query_failures+1))
        if [ "$query_failures" = 2 ];then log AF_READ_RETRY;fi
        # Never issue a focus operation using a partial or previous reply.
        sleep .45
        continue
    fi
'''+s[b:]
    s=one(s,'    sleep .3\ndone','''    # Do not launch full Qt readers at the busiest point of continuous AF.
    case "$active" in
        'E_AutoFocusStatus_RunningCont(3)') sleep .55;;
        *) sleep .3;;
    esac
done''')
    return s

def supervisor(s):
    a=s.index('    quick_route() {')
    b=s.index('    quick_route &',a)
    return s[:a]+(N/'start.inc').read_text()+s[b:]

def tally(s,js):
    # Bound both the wait for a first frame and the bridge after its arrival.
    # A late regular ACK is no reason to show Starting after a physical write.
    s=one(s,'    property double firstStarted:0','''    property double firstStarted:0
    property double firstProgressAt:0
    property double firstNativeAt:0''')
    s=one(s,'        firstCount=0','        firstCount=0;firstProgressAt=0;firstNativeAt=0')
    s=one(s,'Date.now()-firstStarted<2600','''Date.now()-firstStarted<4500 &&
             (firstCount>0 ? Date.now()>=firstProgressAt && Date.now()-firstProgressAt<1500 :
                             Date.now()-firstStarted<2600)''')
    s=one(s,'root.firstRate,rec.uptime)','root.firstRate,rec.uptime,root.firstNativeAt)')
    s=one(s,'''            if(n>0 && !root.firstCount) {
                root.uiLog("first_raw_frame",{frames:n,request:root.firstWanted,seq:v.seq_ack})
                root.firstCount=n
            }''','''            if(n>root.firstCount) {
                if(!root.firstCount)root.uiLog("first_raw_frame",{frames:n,request:root.firstWanted,seq:v.seq_ack})
                root.firstNativeAt=v.uptime_ms
                root.firstProgressAt=Date.now()
                root.firstCount=n
            }''')
    s=one(s,'Math.max(root.firstCount,rec.frames)','root.firstCount>0?root.firstCount:rec.frames')
    js=one(js,'pid, profile, uptime) {','pid, profile, uptime, previous) {')
    js=one(js,'v.uptime_ms-p.sourceBase>2800','''(previous>0 ?
            (!Number.isSafeInteger(previous) || previous<=p.sourceBase || v.uptime_ms<previous ||
             v.uptime_ms-previous>1500 || v.uptime_ms-p.sourceBase>4500) :
            v.uptime_ms-p.sourceBase>2800)''')
    return s,js

def parts():
    m,files=source()
    def get(x):
        k,=[k for k in files if k.endswith('/'+x)]
        return files[k].decode()
    s,j=adapt(supervisor(get('supervisor.sh')),get('FirstReceipt.js'))
    g,j=tally(get('main.qml'),j)
    return {'af-watch.sh':watcher(get('af-watch.sh')), 'supervisor.sh':s,'main.qml':g,'FirstReceipt.js':j}
if __name__=='__main__':
    print({name:sha(data.encode())[:14] for name,data in parts().items()})
