"""Source-only optional B5 pause/seek/end extension. Writes isolated build outputs."""
import importlib.util,json,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[4]
SRC=ROOT/'local-verification/recovery-20261216/player-detail/src'
OUT=ROOT/'local-verification/recovery-20261216/audit-play/hdr-output'
def digest(f):
    import hashlib
    return hashlib.sha256(f.read_bytes()).hexdigest()
WORK=OUT/'still-player'
STAGE=WORK/'src'

def surface(s):
    mark='    function applyState(st) {'
    s=one(s,mark,(HERE/'StillPair.inc').read_text()+'\n'+mark+
          '\n        if (hdrReading || hdrOffered) checkHdrChange(st);')
    s=one(s,'        publish(phase, extra);','        publish(phase, extra);\n        if (st.hdrSerial) acceptHdr(st);')
    s=one(s,'    function retire() {','    function retire() {\n        if(hdrReading || hdrOffered) revokeHdr();')
    s=one(s,'    function handle(command) {','''    function handle(command) {
        if ((hdrReading || hdrOffered) &&
            (command.op==="open" || command.sessionId===activeSession)) revokeHdr();''')
    s=one(s,'            if (epoch !== root.operationEpoch || root.posting || root.closing || token !== activeSession || command !== activeRequest) return;',
          '''            if (epoch !== root.operationEpoch || root.posting || root.closing || token !== activeSession || command !== activeRequest) {
                if (text && text.indexOf('"hdrSerial"')>=0) {
                    try {
                        var old=JSON.parse(text);
                        if (old && old.schema===1 && old.hdrSerial && !root.hdrOwned[old.hdrSerial] &&
                            old.hdrSerial!==root.hdrReading)root.releaseHdr(old.hdrSerial);
                    } catch(e) {}
                }
                return;
            }''')
    return s

def one(s,a,b):
    if s.count(a)!=1:raise ValueError('mismatched B5 source: '+a)
    return s.replace(a,b)

def adapt(s):
    mark='static double now_ms(void)'
    s=one(s,mark,(HERE/'still_worker.inc').read_text()+'\n'+mark)
    s=one(s,'static void close_clip(struct player *p)\n{',
          'static void close_clip(struct player *p)\n{\n    if(still.path)still_retire();')
    s=one(s,'        p->phase = PH_ENDED;', '        p->phase = PH_ENDED;\n        if(still.path)still_request(p);')
    s=one(s,'    const int play=p->phase==PH_PLAYING;', '    const int play=p->phase==PH_PLAYING;\n    if(still.path&&!play)still_retire();')
    s=one(s,'    p->phase=play?PH_PLAYING:PH_PAUSED;', '    p->phase=play?PH_PLAYING:PH_PAUSED;\n    if(still.path&&!play)still_request(p);')
    s=one(s,'    if (!strcmp(op,"seek")) {','    if (!strcmp(op,"hdr-release")) { still_ack(src);return; }\n    if (!strcmp(op,"seek")) {')
    s=one(s,'        p->phase = PH_PAUSED;', '        p->phase = PH_PAUSED;\n        if(still.path)still_request(p);')
    s=one(s,'    } else if (!strcmp(op, "resume") && p->phase == PH_PAUSED) {',
          '    } else if (!strcmp(op, "resume") && p->phase == PH_PAUSED) {\n        if(still.path)still_retire();')
    s=one(s,'        if (m > 0 && (size_t)m < sizeof js) write_http',r'''        if(still.path && (p->phase==PH_PAUSED || p->phase==PH_ENDED) && m>2 &&
           (size_t)m+40<sizeof js) {
            unsigned serial=still_offer();
            if(serial) {
                size_t at=(size_t)m-2;
                int appended=snprintf(js+at,sizeof js-at,",\"hdrSerial\":%u}\n",serial);
                if(appended>0 && (size_t)appended<sizeof js-at)m=(int)at+appended;
            }
        }
        if (m > 0 && (size_t)m < sizeof js) write_http''')
    s=one(s,'    const char *initial = NULL;','    const char *hdr_dir=NULL;\n    const char *initial = NULL;')
    s=one(s,'        else if (!strcmp(a,"--compact-motion"))',
          '        else if (!strcmp(a,"--hdr-dir") && v)hdr_dir=v,i++;\n        else if (!strcmp(a,"--compact-motion"))')
    s=one(s,'    if (initial)\n','    if(hdr_dir && p.banks && p.scale==4)still_init(hdr_dir);\n    if (initial)\n')
    return one(s,'[--compact-motion] [--threads 3]','[--compact-motion] [--hdr-dir PRIVATE] [--threads 3]')

def stage():
    b5=json.loads((SRC.parent/'receipt.json').read_text())
    assert b5['matched'] and b5['guard'] and b5['compact']
    assert all(digest(SRC/k)==v for k,v in b5['sources'].items())
    assert digest(SRC/'display_shoulder.h')==b5['display_hash']
    STAGE.mkdir(parents=True,exist_ok=True)
    for f in SRC.iterdir():
        if f.is_file():shutil.copyfile(f,STAGE/f.name)
    (STAGE/'prr_play.c').write_text(adapt((SRC/'prr_play.c').read_text()))
    for file in ('hdr_frame.h','hdr_frame.c','publish.c'):
        s=(HERE/file).read_text()
        if file!='publish.c':
            prefix='size_t count, ' if file=='hdr_frame.h' else 'size_t n,'
            s=one(s,prefix+'struct hdr_frame *out)',
                prefix+'struct hdr_frame *out,const uint8_t *original,unsigned repairs,'
                'const _Atomic unsigned *epoch,unsigned expected)')
        if file!='hdr_frame.c':
            s=one(s,'const struct hdr_frame *frame)' if file=='publish.c' else 'const struct hdr_frame *out)',
                  'const struct hdr_frame *frame,const char *source,unsigned generation)')
        if file=='hdr_frame.c':
            s='#include <stdatomic.h>\n'+s
            a=s.index('    struct prr_view sdr;')
            b=s.index('    const size_t sp=',a)
            s=s[:a]+'''    out->repairs=repairs;
    memcpy(out->sdr,original,sizeof out->sdr);
'''+s[b:]
            mark='    for(int y=0;y<X2V_DPC_H;y+=4) {'
            s=one(s,mark,mark+'\n        if(atomic_load(epoch)!=expected){free(map);return -1;}')
        if file=='publish.c':
            s=one(s,r'\"frameIndex\":%u,',r'\"frameIndex\":%u,\"source\":\"%s\",\"generation\":%u,')
            s=one(s,'serial,index,HDR_W,HDR_H,','serial,index,source,generation,HDR_W,HDR_H,')
        (STAGE/file).write_text(s)
    return b5

def build():
    import os
    os.environ.update(TMPDIR=str(OUT),ZIG_LOCAL_CACHE_DIR=str(OUT/'zig-local'),
                      ZIG_GLOBAL_CACHE_DIR=str(OUT/'zig-global'))
    b5=stage()
    spec=importlib.util.spec_from_file_location('b5_target_builder',HERE.parents[2]/'prores-raw-encoder/build.py')
    app=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(app)
    app.P=STAGE;app.B=WORK
    inputs=[*app.TARGETS['x2v_prr_play'],'oem_spotmap.c','hdr_frame.c','publish.c']
    report=app.build('x2v_prr_play',inputs,[],['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'])
    assert b5['exports']==report['exports'] and b5['needed']==report['needed']
    report.update(installed=False,base=b5['sha256'],gate='--hdr-dir /tmp/x2v-prr-hdr',
                  additions=sorted(set(report['imports'])-set(b5['imports'])))
    (WORK/'receipt.json').write_text(json.dumps(report,indent=2)+'\n')
    print(report['sha256'],report['additions'])
if __name__=='__main__':build()
