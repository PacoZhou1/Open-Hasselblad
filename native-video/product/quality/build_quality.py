"""Stage only. Overlay for the current 12a baseline; no camera writes."""
from pathlib import Path
import sys, json, tarfile, subprocess, shutil, tempfile
from contextlib import redirect_stdout

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[2]
SRC=ROOT/'native-video/experimental/prores-raw-encoder'
DPC=ROOT/'native-video/experimental/standby-usb-noise-20261209'
OUT=ROOT/'local-verification/quality-20261212'
sys.path[:0]=[str(SRC),str(DPC/'dpc')]
import build as player
import build_multirate_oem_candidate as oem

def build_player(dst):
    src=dst/'src'
    src.mkdir(parents=True)
    target='x2v_prr_play'
    for f in [*player.TARGETS[target],*player.HEADERS,'android_errno.h']:
        shutil.copyfile(SRC/f,src/f)
    for f in ['oem_spotmap.h','oem_spotmap.c']:
        shutil.copyfile(DPC/'oem'/f,src/f)
    shutil.copyfile(HERE/'display_dpc.h',src/'display_dpc.h')
    player.P=src
    player.B=dst
    player.built.clear()
    log=[]
    info=player.build(target,[*player.TARGETS[target],'oem_spotmap.c'],log,
                      ['-DX2V_LOCAL_DPC','-DX2V_GALLERY_METADATA'])
    (dst/'receipt.json').write_text(json.dumps(info,indent=2))
    return dst/target

def preview(t,out):
    shutil.copyfile(HERE/'preview_spots.h',out/'preview_spots.h')
    one=oem.one
    if out.name=='30':
        # Only the full-queue slow path; never hold enc.mu while waiting.
        # 12a's 2 ms expired mid-clip at high gain. Keep a single deadline.
        hdr=ROOT/'native-video/experimental/30fps-slot-wait-20261117m/slot_wait.h'
        wait=one(hdr.read_text(),'deadline.tv_nsec+=2000000L;', 'deadline.tv_nsec+=16000000L;')
        (out/'slot_wait.h').write_text(wait.replace('exceed 2ms','exceed 16ms'))
        assert t.count('#include "slot_wait.h"')==1
    t=one(t,'static uint32_t dpc_sites[X2V_DPC_MAX_SITES];','')
    t=one(t,'#include "oem_spotmap.h"','''#include "oem_spotmap.h"
#include "preview_spots.h"
static _Atomic size_t preview_count;
static uint32_t dpc_sites[X2V_DPC_MAX_SITES];
static _Atomic unsigned preview_fixed;''')
    t=one(t,'    if (err) dpc_count=0;', '''    if (err) dpc_count=0;
    atomic_store_explicit(&preview_count,dpc_count,memory_order_release);''')
    t=one(t,'    if (aligned && atomic_load(&cpair) != 1) return;','''    const size_t points=aligned ? atomic_load_explicit(&preview_count,memory_order_acquire) : 0;
    const int spots=points && u32(frame,0x38)==PV_W && u32(frame,0x3c)==PV_H &&
        u32(frame,0x40)==PV_STRIDE && u32(frame,0x4c)==PV_H &&
        u32(frame,0x50)==PV_STRIDE*PV_H && u32(frame,0x5c)==PV_STRIDE &&
        u32(frame,0x60)==PV_STRIDE*PV_H && u32(frame,0x68)==PV_H/2 &&
        u32(frame,0x6c)==PV_STRIDE*PV_H/2;
    if (aligned && !spots && atomic_load(&cpair) != 1) return;''')
    t=one(t,'        if (pair) {\n            memcpy(cpair_post, p, PV_BYTES);','''        if (spots) {
            unsigned fixed=preview_spots(p,size,dpc_sites,points);
            atomic_store(&preview_fixed,fixed);
        }
        if (pair) {
            memcpy(cpair_post, p, PV_BYTES);''')
    t=one(t,'atomic_load(&col_us_max),','atomic_load(&col_us_max), atomic_load(&preview_fixed),')
    t=one(t,r'\"colour_fix_us_max\":%u,',r'\"colour_fix_us_max\":%u,\"preview_spots\":%u,')
    return t

def photo_handoff(sess):
    # A non-interactive video_off can leave Qt focus unchanged. Only release
    # our full override after the video process is gone and still preview is live.
    marker='        echo ready > "$LIVE/photo-ready.tmp"'
    return oem.one(sess,marker,'''        if [ "${1:-}" = "" ] && [ "${RELEASED:-0}" = 1 ] &&
           [ -n "$p" ] && [ ! -d "/proc/$p" ] &&
           [ "$(getprop init.svc.camera-service)" = running ] &&
           [ "$(field stream_group)" = 'E_StreamGroup_Still16bit(0)' ] &&
           [ "$(field live_view_state)" = 'E_LiveViewState_Active(1)' ] &&
           [ "$(field forward_input_events)" = 'E_CameraKeyOption_Override(3)' ]; then
            timeout 3 odindb-send -s camera -p forward_input_events -- 0 >> "$LOG" 2>&1 || log photo_input_restore_failed
            log "photo_input_restore $(field forward_input_events)"
        fi
'''+marker)

def stage(out):
    parent=ROOT/'releases/x2v-20261212a-input'
    base=json.loads((parent/'verification.json').read_text())
    tar=parent/'x2v-20261212a-package.tar'
    if base['version']!='20261212a' or oem.sha(tar)!=base['sha256']:
        raise ValueError('baseline changed; rebase the overlay first')
    with tarfile.open(tar) as pack:
        def read(s):
            return pack.extractfile('payload/blackbox/'+s).read().decode()
        old='x2v-input-release-20261212a/'
        gui='x2v-native-20261011/gui-tracking-20261212a/'
        sess=photo_handoff(read(old+'session.sh'))
        sup=read(old+'supervisor.sh')
        surface=read(gui+'PrrFrameSurface.qml')
    stage=out/'overlay'
    stage.mkdir()
    exe=build_player(out/'player')
    shutil.copy2(exe,stage/exe.name)
    oem.RATES[25]=dict(oem.RATES[24],source_dir=oem.FUSED/'25',
        binary='libx2v_vot25_fusedhist_candidate_20261117i.so',
        deploy_lib='libx2v_vot25_histogram_20261117i.so',
        profile='x2v-vot-rates-20261113g/25',config_sha='464ad230cf6e197e303a125656521e065bbfe40f3520e0d41e639530174e4434',
        lib_sha='1fad1fe9ab4a32b44f9e92be52f5a99edb8a111b6d73432197c5c2672e576053',
        evidence='device_20261209_25',trial='MODE21_C25_V1')
    oem.RATES[30]['evidence']='device_20261209_30_geometry'
    for fps in (24,25,30):
        d=out/str(fps)
        with (out/f'{fps}.log').open('w') as log,redirect_stdout(log):
            oem.build(fps,d,product=True,preview=preview)
        r=json.loads((d/'receipt.json').read_text())
        obj=Path(r['output'])
        name=f'libx2v_quality{fps}.so'
        shutil.copy2(obj,stage/name)
        sess=oem.one(sess,'LIB=/system/lib64/'+r['deployed_lib']+'\n    LIB_SHA='+r['base_sha256'],
            'LIB=/data/local/tmp/x2v-quality/'+name+'\n    LIB_SHA='+r['sha256']+
            '\n    export X2V_OEM_DPC_PROFILE='+r['session_profile'])
        print(fps,r['session_profile'],obj.stat().st_size)
    sup=oem.one(sup,'SESSION=/blackbox/x2v-input-release-20261212a/session.sh','SESSION=/data/local/tmp/x2v-quality/session.sh')
    sup=oem.one(sup,'PLAY=/system/bin/x2v_prr_play_20261110a','PLAY=/data/local/tmp/x2v-quality/x2v_prr_play')
    surface=oem.one(surface,'interval: 40','interval: root.lastPhase === "paused" || root.lastPhase === "ended" ? 80 : 16')
    surface=oem.one(surface,'function pollState() {','''function pollState() {
        var token = activeSession, command = activeRequest;''')
    surface=oem.one(surface,'if (root.closing) return;\n            var st = null;',
        'if (root.closing || token !== activeSession || command !== activeRequest) return;\n            var st = null;')
    surface=oem.one(surface,'var phase = st.phase;', '''if (st.source && st.source !== activeSource) return;
        var phase = st.phase;''')
    for name,body in [('session.sh',sess),('supervisor.sh',sup),('PrrFrameSurface.qml',surface)]:
        f=stage/name
        f.write_text(body)
        if name.endswith('.sh'):
            subprocess.run(['sh','-n',str(f)],check=True)
    (out/'overlay.json').write_text(json.dumps(dict(base=base['version'],deployed=False,
        files={f.name:oem.sha(f) for f in sorted(stage.iterdir())}),indent=2))
    print(stage)

if __name__=='__main__':
    OUT.mkdir(parents=True,exist_ok=True)
    stage(Path(tempfile.mkdtemp(prefix='build-',dir=OUT)))
