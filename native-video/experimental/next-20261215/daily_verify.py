"""Recheck both chunk boundaries and post-join repairs on the exact generated headers."""
from daily_sites import *
from g50_map import load_map,PRIVATE
import subprocess,tempfile,numpy as np
def verify(soft=False):
    src=HERE.parent/'x2v-touch-tracking-20261110/build-g/30/input-snapshot/native-video/experimental/prores-raw-encoder'
    oem=HERE.parent/'standby-usb-noise-20261209/oem'
    FUS=HERE.parent/'30fps-fix-20261117h/histogram/fused-prototype-i'
    full,extra=load_map()
    cases={}
    with tempfile.TemporaryDirectory()as td:
        t=Path(td)
        np.setdiff1d(full,extra).tofile(t/'base.bin')
        for fps in (24,25,30):
            for weak in ([1] if soft else [0,1]):
                tag='progressive' if soft else 'plus-shadow' if weak else 'source'
                folder=OUT/tag/str(fps)
                inc=B/'integrated'/str(fps)
                dest=t/'check'
                code=t/'test.c'
                cmd=['clang','-DSOFT_RULE='+str(int(soft)),'-std=c11','-D_DARWIN_C_SOURCE','-O2','-Wall','-Wextra','-Werror',
                    '-I',folder,'-I',inc,'-I',src,'-I',oem,'-I',FUS,code,'-o',dest]
                if fps in (24,25):
                    # Seed recurring red and blue sites, including near inter-ticket seams.
                    raw=(HERE.parent/'transition-20261214/test_slice.c').read_text()
                    if weak:
                        raw=one(raw,'#include "slice.h"', '''#include "body_map.h"
#include "shadow.h"
static unsigned shadow_frame_iso;
#include "slice.h"''')
                        raw=one(raw,'int main(void) {','''int main(int argc,char **argv) {
    assert(argc==3);
    FILE *f=fopen(argv[1],"rb");assert(f);
    assert(fread(sites,4,5091,f)==5091&&fclose(f)==0);size_t n=5091;
    assert(shadow_load(sites,&n,argv[2])==42);''')
                        raw=one(raw,'        srand(902+i);','''        shadow_frame_iso=i%2?6400:400;
        srand(902+i);''')
                    raw=one(raw,'!x2v_dpc_repair(ref,','!source_repair(ref,')
                    raw=raw.replace('24+i%2',str(fps))
                    code.write_text(raw)
                    cmd+=['-DX2V_TRIAL_SHADOW='+str(weak)]
                else:
                    raw=(HERE/'shadow_probe.c').read_text()
                    raw=one(raw,'#include "input_dpc.h"',('static unsigned shadow_frame_iso;\n' if weak else '')+'#include "input_dpc.h"')
                    if weak:raw=one(raw,'    x2v_frame_nr=x2v_nr_curve','    shadow_frame_iso=iso;\n    x2v_frame_nr=x2v_nr_curve')
                    code.write_text(raw)
                    cmd+=['-DX2V_FUSED_50_NR=1','-DINDEPENDENT=1','-DWEAK='+str(weak)]
                for mode in (('address,undefined','thread')if fps!=30 else ('address,undefined',)):
                    subprocess.run(cmd+['-fsanitize='+mode,'-fno-sanitize-recover=all'],check=True)
                    msg=subprocess.check_output([dest,t/'base.bin',PRIVATE],text=True,timeout=30)
                    cases[f'{fps}/{tag}/{mode}']=msg.strip() if fps!=30 else '22 impulse checks'
                    print(fps,tag,mode,msg.strip()[:36] or '22 checks',flush=True)
    (OUT/('progressive-tests.json' if soft else 'tests.json')).write_text(json.dumps(cases,indent=2)+'\n')
if __name__=='__main__':verify('--progressive' in sys.argv)
