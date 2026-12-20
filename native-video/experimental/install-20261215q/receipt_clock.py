"""Offline Q follow-up: retain advisory-only semantics, never compare Linux
boottime directly to the receiver's CLOCK_MONOTONIC after suspend."""
from pathlib import Path
import hashlib,json,subprocess,tarfile,tempfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
RELEASE=ROOT/'releases/x2v-20261215q-controls'
QA=ROOT/'local-verification/installation-20261215q'

def one(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b)
def adapt(s,js):
    s=one(s,'sf seq_ack; START_SEQ=$SF','sf seq_ack; START_SEQ=$SF\n        sf uptime_ms; START_TICK=$SF')
    s=one(s,r"""printf '%s %s %s %s\n' "$CMD_ID" "$START_SOURCE" "$s" "$d" """,
             r"""printf '%s %s %s %s %s %s\n' "$CMD_ID" "$START_SOURCE" "$s" "$d" "$START_TICK" "${up%%.*}" """)
    js=one(js,r')\n$/.exec(text)',r') ([1-9][0-9]{0,13}) ([0-9]{1,10})\n$/.exec(text)')
    js=one(js,'seq:Number(t[3]),clip:t[4]', 'seq:Number(t[3]),clip:t[4],sourceBase:Number(t[5]),posted:Number(t[6])')
    js=one(js,'Math.abs(v.uptime_ms-uptime*1000)>2800',
        '''!Number.isSafeInteger(p.sourceBase) || !Number.isSafeInteger(p.posted) ||
        v.uptime_ms<=p.sourceBase || v.uptime_ms-p.sourceBase>2800 ||
        uptime<p.posted-1 || uptime>p.posted+3''')
    return s,js

TEST=r'''
const fs=require("fs"), vm=require("vm"), assert=require("assert")
const load=(file)=>{let c={};vm.runInNewContext(fs.readFileSync(file,'utf8'),c);return c}
const old=load('old.js'), fixed=load('test.js')
for(const row of JSON.parse(fs.readFileSync("rows.json",'utf8'))){
  const p=row.pre,pid=row.pid,id='109082-1',profile='raw_3920_2946_'+row.rate
  const raw=fs.readFileSync("ticket"+row.rate,"utf8")
  const u=p.uptime_ms,sec=row.post
  const t=fixed.ticket(raw,id,pid),before=old.ticket(raw.split(' ').slice(0,4).join(' ')+'\n',id,pid)
  assert(t&&before&&t.sourceBase===u&&t.posted===sec)
  const f={...p,seq_ack:p.seq_ack+1,clip:t.clip,bytes:540121,written:1,submitted:3,harvested:2,
        state:'recording',encoder_ready:1,uptime_ms:u+1200}
  assert(!old.validate(before,f,id,pid,profile,sec+1))
  assert.strictEqual(old.validate(before,f,id,pid,profile,Math.floor(u/1000)+1),1)
  const v=(fields={},now=sec+1)=>fixed.validate(t,{...f,...fields},id,pid,profile,now)
  assert.strictEqual(v(),1)
  for(const d of [{bytes:0},{written:0},{guard:0},{clip:'stale'},{error:1},{state:'idle'},
       {uptime_ms:u-1},{uptime_ms:u},{uptime_ms:u+2801},{seq_ack:p.seq_ack}])assert(!v(d))
  assert(!v({},sec-4)&&!v({},sec+5)&&!fixed.ticket(raw.trim(),id,pid))
}
'''
def proof():
    m=json.loads((RELEASE/'manifest.json').read_text())
    def get(t,k):
        p,=[x for x in m['files'] if x.endswith('/'+k)]
        b=t.extractfile('payload'+p).read()
        assert hashlib.sha256(b).hexdigest()==m['files'][p]
        return b.decode()
    with tarfile.open(RELEASE/m['package']) as t:
        old=get(t,'FirstReceipt.js');orig=get(t,'supervisor.sh')
    s,js=adapt(orig,old)
    subprocess.run(['sh','-n'],input=s,text=True,check=True)
    sf=next(l for l in s.splitlines() if l.startswith('sf() {'))
    publish=next(l for l in s.splitlines() if '>"$RUN/prr.ticket"' in l or '> "$RUN/prr.ticket"' in l)
    extract=s[s.index('        sf seq_ack; START_SEQ='):s.index('        START_SOURCE=0',s.index('        sf seq_ack; START_SEQ='))]
    starts=[float(v.split()[0]) for v in (QA/'qa-events').read_text().splitlines() if v.endswith(' start')]
    assert len(starts)==3
    rows=[]
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        for rate,post in zip((24,25,30),starts):
            r=QA/str(rate)
            pre=json.loads((r/'pre').read_text())
            pid=json.loads((r/'frames.jsonl').read_text().splitlines()[0])['pid']
            clip=json.loads((r/'saved').read_text())['last_clip']
            rows.append(dict(pre=pre,rate=rate,post=int(post),pid=pid))
            script='set -uf\n'+sf+'\nIFS= read -r STL\n'+extract+'''
CMD_ID=109082-1 START_SOURCE="$1" d="$2" up="$3" RUN=.
s=$((START_SEQ+1))
'''+publish
            subprocess.run(['sh','-c',script,'test',str(pid),clip,str(post)],cwd=d,input=(r/'pre').read_text().strip()+'\n',text=True,check=True)
            (d/'prr.ticket').rename(d/f'ticket{rate}')
        for k,v in [('rows.json',json.dumps(rows)),('test.js',js),('old.js',old),('verify.js',TEST)]:
            (d/k).write_text(v)
        subprocess.run(['node','verify.js'],cwd=d,check=True)
    print('PASS 24/25/30: recording replies simulated +1200ms using captured status and start times. Not a screen measurement.')
if __name__=='__main__':proof()
