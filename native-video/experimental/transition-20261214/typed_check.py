from pathlib import Path
import subprocess,tempfile
from patch import HERE

def test():
    s=(HERE/'typed.inc').read_text()
    src=(HERE.parents[2]/'local-verification/remaining-20261214/20261214j/session.sh').read_text()
    flags=src[src.index('drive_number() {'):src.index('drive_guard() {')]
    shell=r'''
set -uf
LIVE=. S9_READ=reader ep_service=91
entry_owner(){ test "$1" = 91; }
cancel_enter(){ test -f cancelled; }
s9_arm(){ echo fallback >&2;return 4; }
timeout(){ if [ "$2" = reader ];then cat reply;else echo unwanted >&2;return 3;fi; }
log(){ :; }
'''
    with tempfile.TemporaryDirectory() as td:
        d=Path(td)
        (d/'job').write_text(shell+flags+s+'\ns9_checked_arm final\n')
        (d/'fullpress').write_text('1\n')
        def check(reply,ok=False):
            (d/'reply').write_text(reply+'\n')
            r=subprocess.run(['sh','job'],cwd=d,capture_output=True,text=True)
            assert (r.returncode==0)==ok, (reply,r)
        check('0 6 3',True)
        for bad in ('0 0 3','0 6 0','0 6','0 6 3 0','2097152 6 3','-1 6 3','0 06 3','4294967296 6 3','0 6 3\n1 2 3','0 6 3;'):
            check(bad)
        (d/'cancelled').touch();check('0 6 3')
    print('PASS typed guard: positive pair only, invalid drive, debug bit, partial, malformed, overflow, cancel')
if __name__=='__main__':test()
