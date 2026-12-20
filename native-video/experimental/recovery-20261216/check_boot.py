"""Replay boot-only state handling, never touch a real manager or device."""
import ast, tempfile, subprocess,sys
from verify_release import HERE,read_version,audit
def verify(v):
    meta,files=read_version(v)
    boot=files[meta['boot']].decode();sup=files[meta['supervisor']].decode()
    needle='export X2V_COLD_WINDOW=$$\nexec /system/bin/sh '+meta['stub']
    assert boot.count(needle)==1 and boot.index('boot-used') < boot.index(needle)
    assert 'exec /system/bin/sh '+meta['supervisor'] in files[meta['stub']].decode()
    assert sup.index('wait "$gate_check"')<sup.index('cold_yield &')
    template=(HERE.parent/'boot-20261215/test_window.py').read_text()
    # Only use the test doubles from the earlier controller.
    pre=next(ast.literal_eval(t.value) for t in ast.parse(template).body
             if isinstance(t,ast.Assign) and getattr(t.targets[0],'id',None)=='pre')
    pre=pre.replace('*) echo true;;','*) echo true;;')
    pre=pre.replace('if [ "$fault" = foreign ];then',
       'if [ "$fault" = unavailable ];then return 1;elif [ "$fault" = slow ] && [ "$clock" -lt 9 ];then return 1;elif [ "$fault" = foreign ];then')
    s=sup[sup.index('cold_owner() {'):sup.index('unset X2V_COLD_WINDOW')]
    k=sup.index('if [ -n "$boot_handoff" ];then')
    s+='\n'+sup[k:sup.index('# Startup should not',k)]
    s=s.replace('/proc/','proc/').replace('timeout 2 dbus-send','dbus_send')
    assert 'odindb-send' not in s and 'dbus-send' not in s and 'setprop' in pre
    cases='ok held late vanished foreign early noaux touch shutdown stuck disabled busy hot slow unavailable'.split()
    for case in cases:
        with tempfile.TemporaryDirectory()as tmp:
            d=HERE.__class__(tmp)
            for folder in ('p','r','l','proc/425'):(d/folder).mkdir(parents=True)
            (d/'service').write_text('running\n')
            (d/'proc/425/exe').touch();(d/'events').touch()
            extra={'disabled':'p/disable','busy':'l/session','shutdown':'r/shutdown-requested'}
            if case in extra:(d/extra[case]).touch()
            r=subprocess.run([audit.MKSH],input=pre+s+'\nexit 0\n',text=True,cwd=d,
                env=dict(PATH='/bin:/usr/bin',fault=case,clock='6'),capture_output=True,timeout=5)
            e=(d/'events').read_text().splitlines()
            assert not r.stderr,(case,r.stderr)
            assert e.count('gui_launch')==int(case in ['ok','late','slow']),(case,e)
            assert e.count('ctl.stop')==int(case in ['ok','late','slow','held','vanished','stuck']),(case,e)
            assert e.count('ctl.start')==int(case in ['held','vanished']),(case,e)
            if 'gui_launch' in e:assert e.index('cold_gui_released')<e.index('gui_launch')
            if case=='unavailable':assert any(x.startswith('cold_owner_timeout') for x in e)
    print('PASS',v,'cold cases',len(cases))
if __name__=='__main__':verify(sys.argv[1])
