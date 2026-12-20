"""Selected AF watcher functions only. No device calls, programs or processes."""
import subprocess
from bundle import ROOT,D2,block,digest


def run(files,tmp):
    source=files['af-watch.sh']
    functions='\n'.join(block(source,name+'() {') for name in
                        ('drive_number','wr_clear','wr_unknown','wr_bad_key','watch_route','afc_available'))
    assert not any(x in functions for x in ('odindb','kill ','/proc/','find_focus','stop_session'))
    saved=(D2/'30/focus').read_text()
    assert "'" not in saved
    code=functions+'\n'+'''set -u
PROD=$PWD LIVE=$PWD
context=viewfinder wr_missing_since= wr_reported=0 wr_invalid=0 wr_incomplete=0
same_owner(){ return "$owner_failed"; }
session_up(){ return 0; }
now(){ :; }
log(){ :; }
timeout(){ [ "$reply" != missing ] || return 142; print "$reply"; }
lost_if_current(){ loss=$1;return 1; }
state_reader=stub owner_failed=0 NOW=100 reply=missing
''' + "live='"+saved+"'\n" + '''
check() {
    loss=no
    watch_route "$2" "$3"; rc=$?
    print "$1 $rc $wr_incomplete $loss"
}
check saved "$live" 0
check incomplete '' 142
NOW=109
check under_timeout '' 142
check recovered "$live" 0
NOW=200;check new_failure '' 142
NOW=210;check timeout '' 142
reply='0 6 3'
check fallback '' 142
reply='0 6 0'
check first_bad '' 142
check second_bad '' 142
check valid_again "$live" 0
reply='0 1 3';check bad_drive '' 142
reply='2097152 6 3';check policy '' 142
owner_failed=1;check different_owner '' 142
'''
    shell=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
    r=subprocess.run([shell,'-s'],input=code,env={'PATH':'/nonexistent'},cwd=tmp,
                     timeout=3,capture_output=True,text=True)
    if r.returncode or r.stderr: raise RuntimeError(r.stderr[-1000:])
    cases={}
    for row in r.stdout.splitlines():
        name,code,incomplete,loss=row.split()
        cases[name]=dict(code=int(code),incomplete=bool(int(incomplete)),loss=loss)
    assert len(cases)==13
    for k in ('saved','recovered','valid_again'):
        assert cases[k]==dict(code=0,incomplete=False,loss='no')
    for k in ('incomplete','under_timeout','new_failure','first_bad'):
        assert cases[k]['code']==2 and cases[k]['loss']=='no'
    assert cases['fallback']==dict(code=0,incomplete=True,loss='no')
    for k,loss in [('timeout','observability_timeout'),('second_bad','route'),('bad_drive','drive'),('policy','policy'),('different_owner','no')]:
        assert cases[k]['loss']==loss and cases[k]['code']==1
    return dict(sha256=digest(source.encode()),cases=cases)
