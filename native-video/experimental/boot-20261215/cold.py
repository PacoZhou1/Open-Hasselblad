"""Bound the initial GUI handoff to the start of an actual boot, not a reload."""
import startup as z4
import fast
import package as b
from package import HERE,ROOT,read,one,sha
V='20261215z6'
PREV=read(ROOT/'releases/x2v-20261215z4-boot/manifest.json')

def control(s):
    s=z4.control(s)
    section=(HERE/'cold_handoff.inc').read_text()
    s=one(s,'log boot_ready\n','log boot_ready\n'+section+'\n')
    i=s.index('# Begin shutdown of the original UI')
    j=s.index('# Startup should not',i)
    s=s[:i]+'''if [ -n "$boot_handoff" ];then
    # Only observations and publishing the remembered request may overlap
    # GUI retirement. No video pipeline or recording starts on this path.
    watch_system
    wake_usb_sample
    if ! wait "$boot_handoff";then
        log cold_gui_leave_stock
        exit 4
    fi
    [ ! -e "$RUN/shutdown-requested" ] && [ ! -e "$PROD/disable" ] || exit 0
    start_overlay
    log cold_gui_started
fi
'''+s[j:]
    return s

def payload():
    files,m=fast.payload()
    boot=m['boot']
    files[boot]=one(files[boot],b'exec /system/bin/sh '+m['stub'].encode(),b'export X2V_COLD_WINDOW=$$\nexec /system/bin/sh '+m['stub'].encode())
    m['files'][boot]=sha(files[boot])
    return files,m

def configure():
    z4.configure()
    fast.PARENT=PREV
    b.V=V
    b.D='/blackbox/x2v-shutter-'+V
    b.G='/blackbox/x2v-native-20261011/gui-startup-'+V
    b.OUT=b.OUT.parent/V
    b.control=control
    b.payload=payload
    b.adapt=lambda s:fast.adapt(s).replace('15z1_selected','15z4_selected').replace('Requires 15z1','Requires 15z4').replace('reload 15z1','reload 15z4')

if __name__=='__main__':
    configure()
    b.main()
