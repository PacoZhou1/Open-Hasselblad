"""Replay only the Q enter tail and its display/receipt gates on a host.
No firmware functions executed. Vendor, storage and key APIs are test doubles."""
from handoff import source,patch,T,HERE
import tempfile,json,subprocess,hashlib
from pathlib import Path
MOCK=r'''
set -uf
LIVE=. LOG=./test.log VIEW=isp TRIAL_VOT=1 ep_service=101 ENTER_CANCELLED=0
ep_group='E_StreamGroup_LiveviewRawCalib(13)'
ep_live='E_LiveViewState_Active(1)'
ep_now=1 ticks=0 rounds=0
cancel_enter(){ [ -e cancel ]; }
cancel_restore(){ log cancel_restore;echo down > session; }
restore_stock(){ log restore_stock;echo down > session; }
cancel_enter_now(){ if cancel_enter;then cancel_restore;exit 12;fi; }
log(){ echo "$*" >> events; }
timeout(){
    [ "$*" = "8 odindb-send -s camera -m set_live_view true" ] || exit 31
    [ "$MODE" != ignored ] && [ "$MODE" != prompt ]
}
sleep(){ :; }
entry_now(){ ep_now=$((ep_now+1)); }
entry_read(){
    rounds=$((rounds+1))
    ep_group='E_StreamGroup_Still14bitHs(18)'
    ep_live='E_LiveViewState_Active(1)'
    case "$MODE" in
        inactive) ep_live='E_LiveViewState_Inactive(0)';;
        unready) ep_group='E_StreamGroup_Max(255)';;
        cold) if [ "$rounds" = 1 ];then ep_live='E_LiveViewState_Inactive(0)';fi;;
        native13) ep_group='E_StreamGroup_LiveviewRawCalib(13)';;
        no_status) return 1;;
    esac
    return 0
}
err(){ if [ "$MODE" = prompt ];then echo 40/2;else echo none;fi; }
entry_owner(){ [ "$1" = 101 ] && [ ! -f changed ]; }
s9_clock(){
    ticks=$((ticks+1));s9_ticks=$((ticks*20))
    if [ "$MODE" != no_colour ] && [ "$ticks" -gt 1 ]; then
        cp during status.json
    fi
}
s9_checked_arm(){
    [ "$1" = final ] || exit 32
    case "$MODE" in
        unarmed) return 1;;
        lost) echo 101 > drive-lost;;
        shutting) touch cancel;;
        replaced) touch changed;;
        malformed) echo 'bad' > status.json;;
        broken) cp bad status.json;;
        blank) cp frozen status.json;;
        stale) cp unrelated status.json;;
        other_rate|old_recording|late_raw|inactive_guard|no_isp) cp "$MODE" status.json;;
        keys) echo 0 > fullpress;;
    esac
    return 0
}
video_af_start(){ log af; }
pref_daemon_start(){ log prefs; }
'''
def extract(s):
    def function(name):
        a=s.index('\n'+name+'() {')+1
        return s[a:s.index('\n}',a)+2]+'\n'
    a=s.index('    # The stock GUI shows its own viewfinder') if '    # The stock GUI shows its own viewfinder' in s else s.index('    # The stock GUI shows its viewfinder',s.index('    s9_prepare || {'))
    end=s.index('\n}',a)
    libs=''.join(function(name) for name in ['entry_idle','s9_status','s9_progress','s9_preview'])
    if 's9_first_idle() {' in s:libs+=function('s9_first_idle')
    tail=s[a:end]
    assert tail.count('set_live_view true')==1 and 'video_af_start' in tail
    assert all(t not in tail for t in ('setprop','/mnt/','/blackbox/','/system/','exec '))
    return MOCK+libs.replace('/proc/','./proc/')+'confirm(){\n'+tail+'\n}\nconfirm\n'

def replay(program,mode,rate):
    with tempfile.TemporaryDirectory() as td:
        p=Path(td)
        (p/'proc/101').mkdir(parents=True)
        def write(n,v):(p/n).write_text(v+'\n')
        def state(name,**over):
            # Use the hardware writer's actual field names and ordering.
            d=json.loads((T/'trial-j'/('sq'+str(rate))/'pre').read_text())
            d.update(over)
            write(name,json.dumps({**d,**over},separators=(',',':')))
        for f,v in [('job',program),('fullpress','1'),('session','entering')]:write(f,v)
        state('status.json',raw_total=29,preview_seen=3)
        state('during')
        state('other_rate',token='GROUP13_MODE21C25_PRR_AF_V1' if rate!=25 else 'GROUP13_MODE21D30_PRR_AF_V1')
        state('old_recording',state='recording')
        state('late_raw',raw_total=26)
        state('inactive_guard',guard=0)
        state('no_isp',isp_view=0)
        state('bad',error=5)
        state('frozen',preview_seen=0)
        state('unrelated',seq_ack=0)
        r=subprocess.run(['/bin/sh','job'],cwd=p,timeout=3,text=True,capture_output=True,
            env={'PATH':'/usr/bin:/bin','MODE':mode,'FPS':str(rate)})
        assert not r.stderr,(mode,r)
        rows=(p/'events').read_text().splitlines()
        ok=(p/'session').read_text()=='up\n'
        assert ok==(r.returncode==0)==('af' in rows)==('prefs' in rows),(mode,r,rows)
        if ok:
            assert (p/'fps').read_text()==str(rate)+'\n'
        else:assert any(x in rows for x in ['restore_stock','cancel_restore']),(mode,r,rows)
        return dict(published=ok,rc=r.returncode)

def main():
    original=source()
    modified=patch(original)
    subprocess.run(['/bin/sh','-n'],input=modified,text=True,check=True)
    good=['ok','native13','cold']
    bad=['inactive','unready','ignored','no_status','prompt','no_colour','unarmed',
         'lost','shutting','replaced','malformed','broken','blank','stale','keys',
         'other_rate','old_recording','late_raw','inactive_guard','no_isp']
    old=extract(original)
    old_accepts=[k for k in bad if replay(old,k,30)['published']]
    new=extract(modified)
    runs={rate:{k:replay(new,k,rate) for k in good+bad} for rate in (24,25,30)}
    for r,group in runs.items():
        for k,v in group.items():
            assert v['published']==(k in good),(k,v)
        assert group['prompt']['rc']==10 and group['shutting']['rc']==12
    hashes=[hashlib.sha256(v.encode()).hexdigest() for v in [original,modified]]
    d=dict(scope='host-only: forced control responses on last stage, no device',hashes=hashes,
           old_negative_cases_reaching_up=old_accepts,patched=runs)
    (HERE/'handoff-results.json').write_text(json.dumps(d,indent=2)+'\n')
    print('Previous simulated admissions:',old_accepts,'/ patched cases:',sum(map(len,runs.values())))
if __name__=='__main__':main()
