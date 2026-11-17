"""Build isolated capture libraries; retain existing ISP/RAW/AF object files."""
from pathlib import Path
import json,subprocess,sys
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
BASE=ROOT/'native-video/experimental/prr-metadata-20261116c'
r=json.loads((BASE/'build-receipt.json').read_text());commands=[]
def run(c):
    p=subprocess.run(c,capture_output=True,text=True)
    if p.returncode:raise RuntimeError(p.stdout+p.stderr)
    commands.append(c)
for source in ('motion_probe','motion_capture','motion_export'):
    cc=r['guard_commands'][0].copy();cc[cc.index('-c'):cc.index('-c')]=['-DX2V_CAPTURE_MODULE=1']
    cc[-3]=str(HERE/(source+'.c'));cc[-1]=str(HERE/(source+'.o'));run(cc)
ld=[a for a in r['guard_commands'][1] if not a.endswith('.o')]
at=ld.index('-Wl,--allow-shlib-undefined')+1
ld[at:at]=[str(HERE/(s+'.o')) for s in ('motion_probe','motion_capture','motion_export')]
ld[-1]=str(HERE/'libx2v_motion_capture_20261117a.so');run(ld)
outputs=[ld[-1]]
for rate in r['rates']:
    fps=rate['fps'];out=HERE/str(fps);out.mkdir(exist_ok=True)
    cc=next(c for c in rate['commands'] if '-c' in c and c[-3].endswith('resident.c')).copy()
    oldsource=Path(cc[-3]);text=oldsource.read_text(encoding='utf-8')
    def replace(a,b):
        global text
        assert text.count(a)==1,(fps,a,text.count(a));text=text.replace(a,b,1)
    replace('#include "prr_mov.h"','#include "prr_mov.h"\n#include "motion_capture.h"\nstatic _Atomic int motion_clip_error;')
    replace('    atomic_fetch_add(&S.in_flight, 1);','    struct x2v_motion_stamp motion_stamp;\n    x2v_motion_clock(&motion_stamp);\n    atomic_fetch_add(&S.in_flight, 1);')
    replace('            atomic_fetch_add(&S.copied, 1);','            uint32_t motion_index=atomic_fetch_add(&S.copied, 1);\n            x2v_motion_frame(motion_index,u32(frame,0xb4),ts,&motion_stamp);')
    # Begin after the output file and header succeed; no motion I/O in RAW callbacks.
    a='    S.clip_begin_ns = now_ns();\n    S.error = 0;\n    atomic_store(&S.state, ST_RECORDING);\n    atomic_store(&S.recording, 1);\n    return 0;\n}\n\n/* Under S.mu:'
    b='    S.clip_begin_ns = now_ns();\n    S.error = 0;\n    int motion_error=x2v_motion_begin(d,'+str(fps)+');\n    atomic_store(&motion_clip_error,motion_error);\n    fprintf(stderr,"X2V_MOTION begin error=%d\\n",motion_error);\n    atomic_store(&S.state, ST_RECORDING);\n    atomic_store(&S.recording, 1);\n    return 0;\n}\n\n/* Under S.mu:'
    replace(a,b)
    # All three formats use the same native IBIS lifecycle. Telemetry files
    # remain PRAW-only; an H.264/DNG recording must not masquerade as standby.
    a='    atomic_store(&S.state, ST_RECORDING);'
    assert text.count(a)==3,(fps,'record-start count',text.count(a))
    text=text.replace(a,a+'\n    x2v_motion_recording(1);')
    replace('static void end_clip(unsigned seq)\n{',
            'static void end_clip(unsigned seq)\n{\n    x2v_motion_recording(0);')
    start=text.index('static void end_clip(unsigned seq)');end=text.index('static void write_file(',start)
    section=text[start:end];marker='    uint32_t written = atomic_load(&S.written);';assert section.count(marker)==1
    section=section.replace(marker,marker+'\n    int motion_error=x2v_motion_end(written);\n    int motion_begin_error=atomic_exchange(&motion_clip_error,0);\n    if(!motion_error)motion_error=motion_begin_error;\n    fprintf(stderr,"X2V_MOTION end frames=%u error=%d\\n",written,motion_error);',1)
    needle=r'gain_missing_frames\":%u,%s,\"error\":%d'
    assert section.count(needle)==1
    section=section.replace(needle,r'gain_missing_frames\":%u,%s,\"motion_error\":%d,\"error\":%d',1)
    needle='stall_json(st, sizeof st), e);';assert section.count(needle)==1
    section=section.replace(needle,'stall_json(st, sizeof st), motion_error, e);',1)
    text=text[:start]+section+text[end:]
    replace('                } else if (!strcmp(verb, "release")) {','                } else if (!strcmp(verb, "release")) {\n                    if (st == ST_RECORDING) end_clip(seq);\n                    x2v_motion_release();')
    replace('                    if (st == ST_RECORDING) end_clip(seq);\n                    vrec_disarm();','                    if (st == ST_RECORDING) end_clip(seq);\n                    x2v_motion_release();\n                    vrec_disarm();')
    src=out/'resident.c';src.write_text(text,encoding='utf-8')
    oldobj=cc[-1];obj=out/'resident.o';cc[-3]=str(src);cc[-1]=str(obj)
    at=cc.index('-I');cc[at:at]=['-I',str(HERE),'-I',str(oldsource.parent)];run(cc)
    link=[str(obj) if a==oldobj else a for a in rate['commands'][-1]]
    link[-1]=str(out/f'libx2v_vot{fps}_motion_20261117a.so');run(link);outputs.append(link[-1])
(HERE/'capture-build.json').write_text(json.dumps({'outputs':outputs,'commands':commands,'unchanged':'existing graph, ISP, AF, exposure and RAW preprocessing objects'},indent=2)+'\n')
print(json.dumps(outputs))
# The session pins the resident payload. Keep its expected identity in the same
# build transaction, so a newly compiled payload cannot use the preceding pin.
subprocess.run([sys.executable,str(HERE/'prepare_runtime.py')],check=True)
