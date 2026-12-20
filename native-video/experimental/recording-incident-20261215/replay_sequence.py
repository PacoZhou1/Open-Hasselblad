"""Replay one control boundary on archived releases; no USB/device IO."""
from pathlib import Path
import hashlib,json,subprocess,tempfile,tarfile
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
B=ROOT/'local-verification/remaining-20261214'
J=ROOT/'local-verification/recording-incident-20261215'
def read(p):return json.loads(p.read_text())
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def archive(p):
    m=read(p/'manifest.json')
    assert sha(p/m['package'])==m['sha256']
    with tarfile.open(p/m['package']) as t:
        return {n.name.split('/')[-1]:t.extractfile(n).read().decode() for n in t if n.name.endswith(('/session.sh','/supervisor.sh','/af-watch.sh'))}
def function(code,name):
    a=code.index('\n'+name+'() {')+1
    return code[a:code.index('\n}',a)+2]+'\n'
def line(code,name):
    return next(x+'\n' for x in code.splitlines() if x.startswith(name+'() {'))
def program(snapshot):
    sup=snapshot['supervisor.sh']
    sess=snapshot['session.sh']
    if 'prr_short_job() {' not in sup:
        wrapper='''log(){ :; }
status_field(){ case "$1" in seq_ack) cat "$LIVE/seq";;state) echo recording;;esac; }
uptime_s(){ echo 1; }
rec_ack(){ return 0; }
'''
        if 'send_record() {' in sess:
            # The selected branch of rec() has already validated the route.
            return wrapper+function(sess,'send_record')+'send_record\n'
        return wrapper+line(sess,'next_seq')+function(sess,'send')+'send "rec $d $codec" 15\n'
    start=function(sup,'start_job')
    a=start.index('        sf seq_ack; START_SEQ=')
    b=start.index('        FIRST_FRAME_LOGGED=',a)
    launch=function(sup,'prr_short_job')
    x=launch.index('    prr_live() {')
    y=launch.index('    . /system/etc/x2v/',x)
    return line(sup,'sf')+line(sup,'valid_pid')+function(sup,'usb_mounted_rw')+'''log(){ echo "$*"; }
admit() {
''' + start[a:b]+launch[x:y]+'''    echo route_admitted
}
admit
'''
def replay(bundle,ack,session="up",drive_lost=False):
    code=program(bundle).replace("/proc/uptime","uptime")
    assert 'setprop' not in code and 'odindb-send' not in code and '/system/' not in code
    with tempfile.TemporaryDirectory() as td:
        cwd=Path(td)
        for tag,v in [('uptime','197.77 800.00'),('fps','30'),('service.pid','4876'),('session',session),('seq','1'),
                      ('mounts','x /mnt/media_rw/ssd exfat rw,x 0 0')]:
            (cwd/tag).write_text(v+'\n')
        if drive_lost:(cwd/'drive-lost').write_text('4876\n')
        status='idle' if ack==1 else 'error'
        env=dict(PATH='/usr/bin:/bin',FPS='30',RUN='.',LIVE='.',X2V_USB_MOUNTS_FILE='mounts',
                 d='capture',codec='prores_raw',
                 STL=json.dumps(dict(state=status,seq_ack=ack,uptime_ms=197777),separators=(',',':')))
        r=subprocess.run(['sh'],cwd=cwd,env=env,input=code,capture_output=True,text=True,timeout=1)
        assert not r.stderr,(r.stderr,code)
        if (cwd/'command').exists():
            assert (cwd/'command').read_text()=='2 rec capture prores_raw\n'
            return 'sent_2'
        if r.returncode==0 and r.stdout.strip()=='route_admitted':return 'advance_to_key_check'
        assert r.returncode==3 and r.stdout.strip()=='rec_refused_session_changed',(r.returncode,r.stdout)
        return 'rejected_session'
def run():
    versions={k:archive(ROOT/f'releases/x2v-202612{k}-controls') for k in ['14h','15q','15s']}
    versions['14j']=archive(B/'20261214j')
    for tag in ('t','y','z'):
        versions['15'+tag]=archive(J/tag/'release')
    for k in ('turng','turnh','turnq'):
        versions[k]={s:(B/'trial-j'/k/s).read_text() for s in ['session.sh','supervisor.sh']}
    output={}
    for k in ['14h','14j','turng','turnh','turnq','15q','15s','15t','15y','15z']:
        v=versions[k]
        row={"normal":replay(v,1),"injected_helper_zero":replay(v,0)}
        if 'prr_short_job() {' in v['supervisor.sh']:
            assert row==dict(normal='advance_to_key_check',injected_helper_zero='rejected_session')
            assert replay(v,1,'down')==replay(v,1,drive_lost=True)=='rejected_session'
        else:
            assert row==dict(normal='sent_2',injected_helper_zero='sent_2')
        row['owner_isolated']='X2V_CAPTURE_OWNER=$$' in v['session.sh']
        row['supervisor_sha256']=hashlib.sha256(v['supervisor.sh'].encode()).hexdigest()
        output[k]=row
        print(k,row['normal'],row['injected_helper_zero'],row['owner_isolated'])
    (HERE/'routing-replay.json').write_text(json.dumps(dict(test='host, same valid route/seq=1; old send with stubbed device ack versus new pre-key admission only; external stale ack injected even for isolated builds',versions=output),indent=2)+'\n')
if __name__=='__main__':run()
