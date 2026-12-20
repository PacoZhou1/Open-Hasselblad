"""Join menu initialization with boot while keeping the Z1 release reproducible."""
import package as base
from package import one, sha, read, HERE

PARENT=read(base.ROOT/'releases/x2v-20261215z1-boot/manifest.json')
V='20261215z2'
z1_control=base.control
z1_payload=base.payload

def control(s):
    s=z1_control(s)
    i=s.index('# Photo preferences are recovered')
    j=s.index('wait "$gate_check"',i)
    s=s[:i]+'log boot_check_join\n'+s[j:]
    s=one(s,'boot_prepare() {',(HERE/'parallel.inc').read_text()+'\nboot_prepare() {\n    boot_pref_init')
    s=one(s,'    command_in\n','    command_in\n    boot_pref_step\n')
    s=one(s,'    [ "$BOOT_REPAIR" = 1 ] || return 0','''    [ "$BOOT_REPAIR" = 1 ] || return 0
    case "$BOOT_PREF" in waiting|running) return 1;; esac''')
    # Bound a cold request even when the GUI comes up before USB/AF. On a
    # persistent read failure leave the manual entry path intact: s9 must
    # recover any leftover journal itself and already refuses unsafe entry.
    s=one(s,'    if [ $((NOW-BOOT_SINCE)) -ge 15 ]; then','''    if [ "$BOOT_PREF" = failed ];then
        boot_abandon preference
        return 0
    fi
    if [ $((NOW-BOOT_SINCE)) -ge 20 ]; then''')
    s=one(s,'    elif [ -f "$GUARD_ORIG" ]; then\n        boot_note drive','''    elif [ "$BOOT_PREF" != done ];then
        boot_note preferences
    elif [ -f "$GUARD_ORIG" ]; then
        boot_note drive''')
    s=one(s,'    boot_wait && return 0','''    boot_wait && return 0
    case "$BOOT_PREF" in waiting|running) return 0;; esac''')
    s=one(s,'    [ "$BOOT_PENDING" = 1 ] || [ "$BOOT_REPAIR" = 1 ] ||','''    [ "$BOOT_PREF" = waiting ] || [ "$BOOT_PREF" = running ] ||
    [ "$BOOT_PENDING" = 1 ] || [ "$BOOT_REPAIR" = 1 ] ||''')
    s=one(s,'       [ "$BOOT_REPAIR" = 0 ] && [ "$BOOT_FAILURE" = 0 ] &&','''       [ "$BOOT_PREF" != waiting ] && [ "$BOOT_PREF" != running ] &&
       [ "$BOOT_REPAIR" = 0 ] && [ "$BOOT_FAILURE" = 0 ] &&''')
    return s

def payload():
    files,m=z1_payload()
    for name in ('boot','stub'):
        path=m[name]
        assert base.M['boot'].encode() in files[path]
        files[path]=files[path].replace(base.M['boot'].encode(),PARENT['boot'].encode())
        m['files'][path]=sha(files[path])
    m.update(requires=PARENT['version'],fallback=PARENT['version'],parent_sha=PARENT['sha256'])
    return files,m

def adapt(s):
    return (base.fresh(s).replace('20261215s',PARENT['version']).replace('15s_selected','15z1_selected')
            .replace('Requires 15s','Requires 15z1').replace('reload 15s','reload 15z1'))

def configure():
    assert PARENT['version']=='20261215z1'
    base.V=V
    base.D='/blackbox/x2v-shutter-'+V
    base.G='/blackbox/x2v-native-20261011/gui-startup-'+V
    base.OUT=base.OUT.parent/V
    base.adapt=adapt
    base.payload=payload
    base.control=control

if __name__=='__main__':
    configure()
    base.main()
