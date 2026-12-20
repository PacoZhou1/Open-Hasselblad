from pathlib import Path
import subprocess, tempfile
HERE=Path(__file__).resolve().parent
p=(HERE/'fast_clock.inc').read_text()
with tempfile.TemporaryDirectory() as tmp:
    script=p.replace('/proc/uptime','./tick')+r'''
set -u
cancel_enter(){ return 1; }
entry_owner(){ return 0; }
ep_service=47
s9_status(){ read value ep_raw ep_pv < tick; }
sleep(){
    index=$((index+1))
    sed -n "$index p" cases >tick
}
index=0
sleep 0
ep_from=32
s9_progress 0 1
echo $? $index
'''
    def check(input,want):
        Path(tmp,'cases').write_text('\n'.join(input)+'\n')
        r=subprocess.check_output(['sh','-c',script],cwd=tmp,timeout=2,text=True)
        assert r.strip()==want,r
    check(['4198.97 32 0','4199.00 32 0','4199.20 38 0'],'2 3')
    check(['4198.97 32 0','4199.12 34 1','4199.21 37 4'],'0 3')
    check(['9.98 32 0','10.01 32 0','10.97 32 0','10.99 32 0'],'1 4')
    print('PASS second rollover, positive colour, stalled source')
