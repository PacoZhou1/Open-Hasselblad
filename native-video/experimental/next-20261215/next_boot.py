"""Isolated derivative of the accepted Z6 controller; host-only build.
Do not send test commands or replace a selected product from this module.
"""
from pathlib import Path
import sys,tarfile,subprocess,json,tempfile,hashlib
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
BOOT=HERE.parent/'boot-20261215'
BT=HERE.parent/'recording-incident-20261215'/'bt'
sys.path.insert(0,str(BOOT))
import package as b, cold, fast
from entry_trace import traced
from package import one,read,sha
V='20261215z7'
PARENT_PATH=ROOT/'releases/x2v-20261215z6-boot'
PARENT=read(PARENT_PATH/'manifest.json')
OUT=ROOT/'local-verification/next-20261215'/V
base_ui=b.ui
base_fresh=b.fresh

def control(s):
    s=cold.control(s)
    s=one(s,'gate_check=$!\n','gate_check=$!\n'+(HERE/'early_class.inc').read_text()+'\n')
    a=s.index('cold_class_ready() {')
    z=s.index('cold_yield() {',a)
    orig=s[a:z].replace('cold_class_ready()', 'ready_once()')
    assert orig.strip() in s[:a]
    s=s[:a]+'''cold_class_ready() {
    # A negative early sample must not move the Z6 fallback deadline.
    [ "$boot_platform" = ready ] || ready_once
}
'''+s[z:]
    s=one(s,'boot_handoff=\nif [ "${X2V_COLD_WINDOW:-}"', '''boot_handoff= boot_platform=unknown
if [ -n "$bootstrap_probe" ];then
    if wait "$bootstrap_probe";then boot_platform=ready; log cold_platform_ready;fi
fi
if [ "${X2V_COLD_WINDOW:-}"''')
    return s
def ui(text):
    s=base_ui(text)
    s=one(s,'    property string usbTicket: ""', '''    property double earlyProbeAt: 0
    property string usbTicket: ""''')
    s=one(s,'        usbTicket=""\n        usbLastReason=', '        usbTicket=""\n        earlyProbeAt=0\n        usbLastReason=')
    return one(s,'            root.usbTrace("waiting_view",v)', '''            // A real question already exists. Overlap the read-only
            // storage probe with constructing the modal. No acknowledgment
            // until normal policy sees the live, visible matching question.
            if (beforeHandoff && !root.usbTicket && v.usb_packet_fresh===true &&
                v.usb_hold===true && v.usb_wait_reason==="none" && rec.fresh &&
                autoPhocusRead && autoPhocus && usbError.ACTION===1 &&
                Number.isInteger(usbError.UID) && usbError.UID>=0) {
                var stamp=Date.now()
                if(FileRequests.write("usb-choice","file:///tmp/x2v-product/phocus.request",String(stamp)+"\\n")) {
                    root.usbTicket=String(stamp)
                    root.earlyProbeAt=stamp
                }
            }
            root.usbTrace("waiting_view",v)''').replace('        var confirmed=usbTicket!=="" && v.usb_confirm===usbTicket',
        '''        if(root.earlyProbeAt && (now<root.earlyProbeAt || now-root.earlyProbeAt>=3000 || !beforeHandoff)) {
            root.usbTicket=""
            root.earlyProbeAt=0
        }
        var confirmed=usbTicket!=="" && v.usb_confirm===usbTicket''')
def configure():
    assert PARENT['version']=='20261215z6'
    assert sha((PARENT_PATH/PARENT['package']).read_bytes())==PARENT['sha256']
    cold.configure()
    fast.PARENT=PARENT
    b.V=V;b.D='/blackbox/x2v-shutter-'+V
    b.G='/blackbox/x2v-native-20261011/gui-startup-'+V
    b.OUT=OUT
    b.control=control
    b.ui=ui
    b.fresh=lambda s:traced(base_fresh(s),one)
    b.adapt=lambda s:fast.adapt(s).replace('15z1_selected','15z6_selected').replace('Requires 15z1','Requires 15z6').replace('reload 15z1','reload 15z6')
if __name__=='__main__':
    configure()
    b.main()
