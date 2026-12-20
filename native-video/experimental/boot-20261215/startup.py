"""Use the stock verifier. Prepare the menu and boot handshake concurrently."""
import fast
import package as b
from package import HERE,ROOT,read,one
V='20261215z4'
PREV=read(ROOT/'releases/x2v-20261215z2-boot/manifest.json')

def control(s):
    s=fast.control(s)
    i=s.index('# One supervisor per boot;')
    j=s.index('[ -f "$LOG" ] && mv',i)
    s=s[:i]+(HERE/'ownership.inc').read_text()+s[j:]
    # Do not block shell parsing and settings reads on the full OEM GUI
    # identity check. Do not touch the GUI until the check completes.
    i=s.index('log boot_check_join')
    j=s.index('# X2D II 1.3.16.2.',i)
    check=s[i:j]
    s=s[:i]+s[j:]
    s=one(s,'log "boot_ready"','')
    s=one(s,'# ---- main ----',check+'''log boot_ready
# ---- main ----''')
    s=one(s,'load; boot_prepare; publish','''load; boot_prepare; publish
# Begin shutdown of the original UI in parallel with the first read-only
# power and storage samples. Never present two camera GUIs at once.
if [ "$(getprop init.svc.camera-gui)" = running ];then
    log stock_gui_yield
    stop_stock_gui &
    boot_yield=$!
    watch_system
    wake_usb_sample
    wait "$boot_yield"
    log stock_gui_yielded
fi''')
    s=one(s,'    log "usb_chooser_probe $PHOCUS_ID"','''    # A new native question cannot reuse an old packet. Start its query
    # immediately once any preceding sample has completed, not a tick later.
    WAKE_USB_T=-10
    log "usb_chooser_probe $PHOCUS_ID"''')
    return s

def configure():
    fast.configure()
    fast.PARENT=PREV
    b.V=V
    b.D='/blackbox/x2v-shutter-'+V
    b.G='/blackbox/x2v-native-20261011/gui-startup-'+V
    b.OUT=b.OUT.parent/V
    b.control=control
    b.adapt=lambda s:fast.adapt(s).replace('15z1_selected','15z2_selected').replace('Requires 15z1','Requires 15z2').replace('reload 15z1','reload 15z2')

if __name__=='__main__':
    configure()
    b.main()
