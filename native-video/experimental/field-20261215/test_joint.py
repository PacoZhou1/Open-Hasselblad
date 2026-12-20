from joint_entry import *
import re,tempfile,os
exe=ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
def snippets():
    s=combine(script())
    def f(k):
        a=s.index('\n'+k+'() {')
        return s[a:s.index('\n}',a)+2]+'\n'
    fields=[next(l for l in s.splitlines()if l.startswith(k+'=')) for k in ('BUSY','IDLE','STATE')]
    body='\n'.join(fields)+'\n'
    body+=f('entry_read')+f('entry_parse_graph')+f('entry_intent_read')+f('entry_parse_intent')
    body=one(body,'[ "/proc/$ep_service/exe" -ef "$SERVICE" ]','entry_owner "$ep_service"')
    body+=s[s.index('joint_entry_read() {'):s.index('entry_idle() {')]
    return fields,body
fake=r'''
set -u
s9_ticks=1010
af_intent_pid=70 ep_service=70 owner=70 cancelled=0
s9_clock(){ :; }
entry_owner(){ [ "$1" = "$owner" ]; }
cancel_enter(){ [ "$cancelled" = 1 ]; }
af_intent_decimal(){ case "$1" in ""|*[!0-9]*)return 1;;esac; }
log(){ :; }
timeout(){
    [ "$2" = odindb-send ] && [ "$3 $4 $5" = "-s camera -p" ] && [ "$#" = 6 ] || exit 80
    echo "$6" >>calls
    case "$6" in *crop_mode_current,*)
        [ "$kind" != drop ] || exit 69;cat stream;;
        *crop_mode_current) cat graph;;
        *) cat af;;
    esac
}
'''
drive=r'''
joint_snapshot_once normal || exit 5
case "$kind" in
    wait) s9_ticks=$((s9_ticks+21));;
    edge) s9_ticks=$((s9_ticks+20));;
    reverse) s9_ticks=$((s9_ticks-1));;
    restart) owner=71;;
    wrong) af_intent_pid=71;;
    cancel) cancelled=1;;
esac
ep_need=255
if joint_consume;then
    echo joint
    joint_consume && exit 6
elif entry_intent_read initial;then echo legacy
else echo rejected;fi
echo "$ep_group $ep_live"
'''
def run():
    keys,body=snippets()
    cmd=fake+body+drive
    def fields(q):return keys[q].split('=')[1].split(',')
    group=dict.fromkeys(fields(0)+fields(1),'false')
    group['exposures_processing_counter']='0'
    group.update(zip(fields(2),['E_LiveViewState_Active(1)','E_LiveviewTransportMode_None(0)','E_StreamGroup_Still16bit(0)','E_CropMode_None(0)']))
    focus=dict(touch_tracking='false',arbitrary_tracking='false',focus_point='8765',af_status='E_AutoFocusStatus_Idle(1)',
            find_focus_active='false',find_focus_extended_active='false',start_session_active='false',stop_session_active='false')
    def lines(d):return [k+' = '+v for k,v in d.items()]
    normal=lines(dict(group,**focus))
    seen={}
    def check(path,tag,values,expect):
        for name,rows in [('graph',lines(group)),('af',lines(focus)),('stream',values)]:
            (path/name).write_text('\n'.join(rows)+'\n')
        (path/'calls').write_text('')
        r=subprocess.run([exe,'-s'],input=cmd,text=True,capture_output=True,timeout=4,cwd=path,env={**os.environ,'kind':tag})
        calls=(path/'calls').read_text().splitlines()
        assert r.stdout.splitlines()[:1]==[expect],(tag,r,calls)
        if expect=='joint':assert len(calls)==1
        seen[tag]=[expect,len(calls)]
    with tempfile.TemporaryDirectory()as td:
        path=Path(td)
        for tag in ('ok','edge','reordered','wait','reverse','restart','wrong','cancel','drop'):
            check(path,tag,normal[::-1] if tag=='reordered' else normal,
                  'joint' if tag in ('ok','edge','reordered') else 'legacy' if tag in ('wait','reverse','drop') else 'rejected')
        for i,line in enumerate(normal):
            check(path,f'missing-{i}',normal[:i]+normal[i+1:],'legacy')
            check(path,f'duplicate-{i}',normal+[line],'legacy')
            check(path,f'bad-{i}',normal[:i]+[line.split(' = ')[0]+' = refused']+normal[i+1:],'legacy')
        check(path,'unknown',normal+['stale = 9'],'legacy')
        check(path,'busy-motion',[a if not a.startswith('find_focus_active') else 'find_focus_active = true' for a in normal],'legacy')
    print('PASS',len(seen),'fixture responses',seen['ok'],seen['restart'])
    (WORK/'switch/replay.json').write_text(json.dumps(seen,indent=2)+'\n')
if __name__=='__main__':run()
