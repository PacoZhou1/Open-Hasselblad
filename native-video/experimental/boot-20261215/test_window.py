"""Replay cold GUI retirement under mksh, using the packaged code and simulated init."""
from pathlib import Path
import tempfile,subprocess,tarfile
import package as b,cold
cold.configure()
mk=b.ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
with tarfile.open(b.OUT/'release'/('x2v-'+b.V+'-package.tar')) as t:
    supervisor=t.extractfile('payload'+b.D+'/supervisor.sh').read().decode()
    boot=t.extractfile('payload'+b.fresh(b.M['boot'])).read().decode()
assert 'export X2V_COLD_WINDOW=$$' in boot
assert supervisor.index('wait "$gate_check"') < supervisor.index('cold_yield &')
source=supervisor[supervisor.index('cold_owner() {'):supervisor.index('unset X2V_COLD_WINDOW')]
source=source.replace('/proc/','proc/').replace('timeout 2 dbus-send','dbus_send')
start=supervisor.index('if [ -n "$boot_handoff" ];then')
source+='\n'+supervisor[start:supervisor.index('# Startup should not',start)]
pre='''
set -uf
RUN=r PROD=p LIVE=l GUI=proc/425/exe
now(){ NOW=$clock; }
valid_pid(){ [ "$1" = 425 ]; }
log(){ echo "$1" >> events; }
watch_system(){ :; }
wake_usb_sample(){ :; }
start_overlay(){ log "gui_launch"; }
getprop(){
    case "$1" in
        ro.persistent_properties.ready) if [ "$fault" = early ];then echo false;else echo true;fi;;
        ro.boottime.camera-test) if [ "$fault" != noaux ];then echo 4310011;fi;;
        init.svc.camera-gui) cat service;;
        init.svc.camera-service) echo running;;
        persist.hbl.touchtest) if [ "$fault" = touch ];then echo 1;else echo 0;fi;;
    esac
}
setprop(){
    echo "$1" >> events
    if [ "$1" = ctl.stop ] && [ "$fault" != stuck ];then
        echo stopped > service
        mv proc/425 proc/gone
    fi
}
pidof(){ [ -d proc/425 ] && echo 425; }
sleep(){ clock=$((clock+1)); }
dbus_send(){
    case "$*" in
        *GetConnectionUnixProcessID*) if [ "$fault" = foreign ];then echo 'uint32 593';else echo 'uint32 425';fi;;
        *NameHasOwner*)
            case "$fault" in
                vanished) return 2;;
                held) echo 'boolean true';;
                late) if [ "$clock" -lt 9 ];then echo 'boolean true';else echo 'boolean false';fi;;
                *) echo 'boolean false';;
            esac;;
    esac
}
case "$fault" in hot) :;; *) X2V_COLD_WINDOW=$$;; esac
'''
cases='ok held late vanished foreign early noaux touch shutdown stuck disabled busy hot'.split()
for case in cases:
    with tempfile.TemporaryDirectory() as folder:
        d=Path(folder)
        for path in ['p','r','l','proc/425']:(d/path).mkdir(parents=True)
        (d/'service').write_text('running\n')
        (d/'proc/425/exe').touch()
        (d/'events').touch()
        if case=='disabled':(d/'p/disable').touch()
        if case=='busy':(d/'l/session').touch()
        if case=='shutdown':(d/'r/shutdown-requested').touch()
        env=dict(PATH='/bin:/usr/bin',fault=case,clock='6')
        p=subprocess.run([str(mk)],input=pre+source+'\nexit 0\n',text=True,
                         cwd=d,env=env,capture_output=True,timeout=3)
        events=(d/'events').read_text().splitlines()
        assert not p.stderr,(case,p.stderr)
        assert events.count('gui_launch')==int(case in ['ok','late']),(case,events)
        assert events.count('ctl.stop')==int(case in ['ok','late','held','vanished','stuck']),(case,events)
        assert events.count('ctl.start')==int(case in ['held','vanished']),(case,events)
        if case in ['ok','late']:assert events.index('cold_gui_released')<events.index('gui_launch')
print('PASS',len(cases),'cold handoffs: original name, readiness, delayed release and fallback')
