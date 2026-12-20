"""Use the deployed lock/owner code with a temporary proc, including the 422:103 collision."""
from pathlib import Path
import os,subprocess,tarfile,tempfile
import package as b,sys
if '--cold' in sys.argv:
    import cold as edition
else:
    import startup as edition
edition.configure()
mk=b.ROOT/'native-video/outputs/runtime/mksh-r56-host/mksh'
with tarfile.open(b.OUT/'release'/('x2v-'+b.V+'-package.tar')) as t:
    source=t.extractfile('payload'+b.D+'/supervisor.sh').read().decode()
def snip(s,a,z):return s[s.index(a):s.index(z,s.index(a))]
defs=snip(source,'valid_pid() {','verify() {')
old=snip(b.originals()[b.M['supervisor']].decode(),'# One supervisor per boot;', '[ -f "$LOG" ] && mv')
new=snip(source,'# A process number','[ -f "$LOG" ] && mv')
# Shape of the two records from photo1: identical PID & start tick,
# but the new occupant is a stock process. No device identifiers needed.
def run(lock,boot,cmd,expect):
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        for p in ['proc/422','proc/sys/kernel','lock','run']:(d/p).mkdir(parents=True)
        (d/'proc/sys/kernel/random').mkdir()
        (d/'proc/sys/kernel/random/boot_id').write_text('this-boot\n')
        (d/'proc/422/stat').write_text('422 (test) S '+'0 '*18+'103 1 2\n')
        (d/'proc/422/cmdline').write_bytes(cmd.encode()+b'\0')
        (d/'lock/owner').write_text('422 103\n')
        if boot:(d/'lock/boot').write_text(boot+'\n')
        (d/'flock.c').write_text('#include <sys/file.h>\nint main(){return flock(8,LOCK_EX|LOCK_NB)!=0;}\n')
        subprocess.run(['cc','flock.c','-o','flock'],cwd=d,check=True)
        src='''set -uf
LOCK=lock RUN=run
mkdir proc/$$
cp proc/422/stat proc/$$/stat
'''+(defs+lock).replace('/proc/','proc/').replace('toybox flock','./flock')+'\necho took\n'
        p=subprocess.run([str(mk)],input=src,cwd=d,capture_output=True,text=True,timeout=4)
        assert p.returncode==0 and bool(p.stdout.strip())==expect,(p.returncode,p.stdout,p.stderr,cmd)
        assert ((d/'lock/owner').read_text().strip()!='422 103')==expect
        if expect and lock==new:assert (d/'lock/boot').read_text().strip()=='this-boot'
stock='/system/bin/tee-supplicant'
active='/system/bin/sh\0/blackbox/x2v-shutter-20261215z4/supervisor.sh'
run(old,None,stock,False)
for stamp,command,can_start in [(None,stock,True),(None,active,False),
        ('this-boot',active,False),('last-boot',stock,True),('this-boot',stock,True)]:
    run(new,stamp,command,can_start)
print("PASS: old false positive; new cold, previous owner and live duplicate cases")
