"""Create isolated candidates from accepted sources; never edit installed/source inputs."""
from pathlib import Path
import difflib,json,subprocess,hashlib
H=Path(__file__).resolve().parent;R=H.parents[3];BASE=R/'native-video/experimental/gyro-ibis-20261117';GUI=R/'releases/x2v-20261117f-startup-fixes/files/blackbox/x2v-native-20261011/gui-tracking-20261117q'
def once(s,a,b):assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
patches=[]
def write_candidate(original,target,text):
 target.parent.mkdir(parents=True,exist_ok=True);target.write_text(text)
 return ''.join(difflib.unified_diff(original.read_text().splitlines(True),text.splitlines(True),fromfile=str(original.relative_to(R)),tofile=str(target.relative_to(R))))
header='''#ifndef X2V_WRITER_FAILURE_H
#define X2V_WRITER_FAILURE_H
#include <stdatomic.h>
#include <errno.h>
#include "capture_fault_diag.h"
/* One clip, one terminal writer error. A successful O_DIRECT fallback is not an error. */
static _Atomic int x2v_writer_error;
static _Atomic int x2v_prepare_error;
static _Atomic uint32_t x2v_prepare_stage,x2v_prepare_frame;
static _Atomic uint64_t x2v_prepare_source_us;
static inline void x2v_prepare_note(int error,uint32_t stage,uint32_t frame,uint64_t source_us){
 int zero=0;if(atomic_compare_exchange_strong(&x2v_prepare_error,&zero,error?error:EIO)){
  atomic_store(&x2v_prepare_stage,stage);atomic_store(&x2v_prepare_frame,frame);atomic_store(&x2v_prepare_source_us,source_us);x2v_diag_prepare_ae();
 }
}
static inline void x2v_writer_reset(void){atomic_store_explicit(&x2v_writer_error,0,memory_order_release);atomic_store(&x2v_prepare_error,0);atomic_store(&x2v_prepare_stage,0);atomic_store(&x2v_prepare_frame,0);atomic_store(&x2v_prepare_source_us,0);x2v_diag_reset();}
static inline void x2v_writer_note(int error){int zero=0;atomic_compare_exchange_strong_explicit(&x2v_writer_error,&zero,error?error:EIO,memory_order_acq_rel,memory_order_acquire);}
static inline int x2v_writer_failure(void){return atomic_load_explicit(&x2v_writer_error,memory_order_acquire);}
/* A failed partial keeps its bytes for diagnosis, without adding a success index. */
static inline void x2v_prr_abort_index(struct prr_mov *m){
 if(m->fd>=0)close(m->fd);m->fd=-1;
 free(m->sizes);free(m->offsets);free(m->durations);free(m->keys);
 m->sizes=NULL;m->offsets=NULL;m->durations=NULL;m->keys=NULL;
}
#endif
'''
(H/'writer_failure.h').write_text(header)
for fps in [24,25,30]:
 p=BASE/str(fps)/'resident.c';s=p.read_text();s=once(s,'#include <unistd.h>','#include <unistd.h>\n#include "writer_failure.h"')
 s=once(s,'        if (w <= 0) return -1;', '        if (w <= 0) { if (!w) errno = EIO; return -1; }')
 s=once(s,'static void reset_counters(void)\n{','static void reset_counters(void)\n{\n    x2v_writer_reset();')
 a='''        int e = ring_write(fd, from, to), err = e ? errno : 0;
        if (e && direct && !ring_write(ofd, from, to)) {
            fprintf(stderr, "X2V_RESIDENT direct_write_failed errno=%d; ordinary writes from %llu\\n", err,
                    (unsigned long long)from);
            e = 0;
            direct = -1;
        }
'''
 b='''        int e = ring_write(fd, from, to), err = e ? errno : 0;
        if (e && direct) {
            if (!ring_write(ofd, from, to)) {
                fprintf(stderr, "X2V_RESIDENT direct_write_failed errno=%d; ordinary writes from %llu\\n", err,
                        (unsigned long long)from);
                e = 0;
                direct = -1;
            } else err = errno;
        }
        if (e) x2v_writer_note(err);
''';s=once(s,a,b)
 s=once(s,'    int e = drained() ? 0 : ETIMEDOUT;','    int e = x2v_writer_failure();\n    if (!e && !drained()) e = ETIMEDOUT;')
 s=once(s,'        int failed = from < to && ring_write(S.mov.fd, from, to);','        int failed = from < to && ring_write(S.mov.fd, from, to);\n        if (failed) { x2v_writer_note(errno); e = x2v_writer_failure(); }')
 s=once(s,'    if (prr_mov_close(&S.mov) && !e) e = EIO;','    if (e) x2v_prr_abort_index(&S.mov);\n    else if (prr_mov_close(&S.mov)) e = EIO;')
 s=once(s,'        uint64_t t = now_ns();\n        if (t >= next_status)', '''        /* Only the controller ends a clip; the writer must never reenter its
         * own drain/mutex path. Keep the first I/O error for the failed take. */
        if (atomic_load(&S.state) == ST_RECORDING && S.mode == MODE_PRR && x2v_writer_failure()) {
            fprintf(stderr,"X2V_RESIDENT writer_autostop error=%d\\n",x2v_writer_failure());
            end_clip(ack);
        }
        uint64_t t = now_ns();
        if (t >= next_status)''')
 s=once(s,'    if (pthread_mutex_trylock(&fused_mu)) return EAGAIN;', '    if (pthread_mutex_trylock(&fused_mu)) { x2v_prepare_note(EAGAIN,1,u32(frame,0xb4),u64(frame,0x30)); return EAGAIN; }')
 s=once(s,'    if (fs < 0) { pthread_mutex_unlock(&fused_mu); return EAGAIN; }','    if (fs < 0) { x2v_prepare_note(EAGAIN,2,u32(frame,0xb4),u64(frame,0x30)); pthread_mutex_unlock(&fused_mu); return EAGAIN; }')
 s=once(s,'    if (rc) {\n        pthread_mutex_lock(&enc.mu);','    if (rc) {\n        x2v_prepare_note(rc,3,u32(frame,0xb4),u64(frame,0x30));\n        pthread_mutex_lock(&enc.mu);')
 s=once(s,r'gain_missing_frames\":%u,%s,\"motion_error',r'gain_missing_frames\":%u,\"prepare_failure_code\":%d,\"prepare_failure_stage\":%u,\"prepare_failure_frame_id\":%u,\"prepare_failure_source_us\":%llu,%s,\"motion_error')
 s=once(s,'atomic_load(&S.gain_missing), stall_json(st, sizeof st), motion_error, e);','atomic_load(&S.gain_missing), atomic_load(&x2v_prepare_error),atomic_load(&x2v_prepare_stage),atomic_load(&x2v_prepare_frame),(unsigned long long)atomic_load(&x2v_prepare_source_us), stall_json(st, sizeof st), motion_error, e);')
 patches.append(write_candidate(p,H/str(fps)/'resident.c',s))
p=R/'releases/x2v-20261117f-startup-fixes/files/system/etc/x2v/x2v_video_supervisor_20261117f.sh';s=p.read_text()
s=once(s,'watch_storage() {','''# The resident may stop itself after a terminal write error. Release only
# this supervisor's recording token and never call a failed partial "saved".
watch_recording_error() {
    [ "$S_SES" = up ] && [ "$S_ST" = error ] && [ -z "$JOB" ] && [ "$WAKE_WANT" = 1 ] || return 0
    sf error
    LAST=error; DETAIL="录像写入失败（${SF:-unknown}），未保存为完整视频"
    log "recording_error error=${SF:-unknown}"
    wake 0
}
watch_storage() {''')
s=once(s,'    watch_storage\n','    watch_storage\n    watch_recording_error\n')
patches.append(write_candidate(p,H/'supervisor.sh',s));(H/'01-writer-error.patch').write_text(''.join(patches))
# GUI intent patch is independent of the writer patch and of AF's overlay changes.
patches=[];p=GUI/'main.qml';s=p.read_text()
s=once(s,'        busy: rec.busy','        busy: rec.busy || root.pendingRecordAfterExposure !== null || bodyKeys.startCommandPending')
s=once(s,'        profileAskedAt = Date.now();','        root.cancelPendingExposureRecord("profile");\n        profileAskedAt = Date.now();')
s=once(s,'        function setVideoMode(value) {','        function setVideoMode(value) {\n            if (!value) root.cancelPendingExposureRecord("mode");')
s=once(s,'        function stop() { root.pendingRecordAfterExposure = null; root.writeCmd("stop"); return true; }','''        function stop() {
            var waiting = root.pendingRecordAfterExposure !== null;
            root.cancelPendingExposureRecord("stop");
            if (!waiting) root.writeCmd("stop");
            return true;
        }''')
s=once(s,'    property var pendingRecordAfterExposure: null','''    property var pendingRecordAfterExposure: null
    property int recordIntentEpoch: 0
    function cancelPendingExposureRecord(reason) {
        recordIntentEpoch++;
        if (root.pendingRecordAfterExposure === null) return;
        root.pendingRecordAfterExposure = null;
        bodyKeys.cancelPendingStart();
        root.uiLog("record_exposure_cancelled", {result: reason});
    }''')
s=once(s,'if (!recorder.videoMode || !rec.backendReady || modeTransition.active || root.publishedSourcePid <= 0)','if (!recorder.videoMode || !rec.backendReady || modeTransition.active || root.publishedSourcePid <= 0 ||\n                profileSelection.selectedProfileId !== rec.profileId)')
s=once(s,'            root.pendingRecordAfterExposure = {pid: root.publishedSourcePid};','            root.pendingRecordAfterExposure = {pid: root.publishedSourcePid,\n                profile: rec.profileId, epoch: root.recordIntentEpoch};')
s=once(s,'if (result === "done" && pending.pid === root.publishedSourcePid &&','if (result === "done" && pending.pid === root.publishedSourcePid &&\n                pending.epoch === root.recordIntentEpoch && pending.profile === rec.profileId &&\n                pending.profile === profileSelection.selectedProfileId &&')
s=once(s,'            bodyKeys.startCommandPending = false;\n            bodyKeys.hardwareStopPending = false;','            bodyKeys.cancelPendingStart();')
s=once(s,'        root.pendingRecordAfterExposure = null;\n        resetShutterCounter();','        root.cancelPendingExposureRecord("source");\n        resetShutterCounter();')
patches.append(write_candidate(p,H/'gui/main.qml',s))
p=GUI/'BodyKeys.qml';s=p.read_text();s=once(s,'    function stopRecording() { recorder.stop(); }','''    function cancelPendingStart() {
        startCommandPending = false;
        hardwareStopPending = false;
        commandDeadline.stop();
    }
    function stopRecording() { recorder.stop(); }''');patches.append(write_candidate(p,H/'gui/BodyKeys.qml',s))
(H/'02-exposure-record-intent.patch').write_text(''.join(patches))
# Optional first-fault diagnostics; no frame-by-frame SDK calls or file I/O.
(H/'capture_fault_diag.h').write_text(r'''#ifndef X2V_CAPTURE_FAULT_DIAG_H
#define X2V_CAPTURE_FAULT_DIAG_H
#include <stdint.h>
#include <stdatomic.h>
#ifndef X2V_CAPTURE_FAULT_DIAGNOSTICS
#define X2V_CAPTURE_FAULT_DIAGNOSTICS 0
#endif
extern int x2v_prr_cached_ae(uint32_t out[3]) __attribute__((weak));
static _Atomic uint64_t x2v_raw_previous_word,x2v_raw_before_us,x2v_raw_after_us;
static _Atomic uint32_t x2v_raw_before_id,x2v_raw_after_id;
static _Atomic int x2v_raw_gap_seen,x2v_prepare_ae_valid;
static uint32_t x2v_prepare_ae[3];
static inline void x2v_diag_reset(void){
 atomic_store(&x2v_raw_previous_word,0);atomic_store(&x2v_raw_gap_seen,0);
 atomic_store(&x2v_raw_before_us,0);atomic_store(&x2v_raw_after_us,0);
 atomic_store(&x2v_raw_before_id,0);atomic_store(&x2v_raw_after_id,0);
 atomic_store(&x2v_prepare_ae_valid,0);x2v_prepare_ae[0]=x2v_prepare_ae[1]=x2v_prepare_ae[2]=0;
}
static inline void x2v_diag_prepare_ae(void){
#if X2V_CAPTURE_FAULT_DIAGNOSTICS
 uint32_t words[3];if(x2v_prr_cached_ae&&!x2v_prr_cached_ae(words)){
  for(unsigned i=0;i<3;i++)x2v_prepare_ae[i]=words[i];atomic_store(&x2v_prepare_ae_valid,1);
 }
#endif
}
static inline void x2v_diag_raw(uint32_t sequence,uint64_t source_us,unsigned fps){
#if X2V_CAPTURE_FAULT_DIAGNOSTICS
 uint64_t word=((uint64_t)sequence<<32)|(uint32_t)source_us;
 uint64_t prev=atomic_exchange_explicit(&x2v_raw_previous_word,word,memory_order_relaxed);
 if(!prev||!fps)return;
 uint32_t before=(uint32_t)(prev>>32),delta_us=(uint32_t)source_us-(uint32_t)prev;
 /* One atomic tuple preserves ID/time pairing even with concurrent callers.
  * Modular us delta reconstructs the previous full timestamp across 2^32 us. */
 int32_t signed_delta=(int32_t)delta_us;
 if(sequence-before!=1u||signed_delta<=0||(uint32_t)signed_delta>1500000u/fps){
  int zero=0;if(atomic_compare_exchange_strong(&x2v_raw_gap_seen,&zero,1)){
   atomic_store(&x2v_raw_before_id,before);atomic_store(&x2v_raw_after_id,sequence);
   atomic_store(&x2v_raw_before_us,(uint64_t)((int64_t)source_us-signed_delta));atomic_store(&x2v_raw_after_us,source_us);
  }
 }
#else
 (void)sequence;(void)source_us;(void)fps;
#endif
}
#endif
''')
diagpatch=[]
for fps in [24,25,30]:
 p=H/str(fps)/'resident.c';before=p.read_text();s=before
 s=once(s,'        atomic_fetch_add(&S.seen, 1);','        atomic_fetch_add(&S.seen, 1);\n        if (ok) x2v_diag_raw(u32(frame,0xb4),u64(frame,0x30),'+str(fps)+');')
 s=once(s,'    char j[1024], st[192];\n    int n = snprintf(j, sizeof j,\n        "{\\\"schema\\\":1,\\\"format\\\":\\\"ProRes RAW', '    char j[1536], st[192];\n    int n = snprintf(j, sizeof j,\n        "{\\\"schema\\\":1,\\\"format\\\":\\\"ProRes RAW')
 s=once(s,r'gain_missing_frames\":%u,\"prepare_failure_code',r'gain_missing_frames\":%u,\"capture_fault_diag\":%d,\"raw_gap_before_id\":%u,\"raw_gap_after_id\":%u,\"raw_gap_before_us\":%llu,\"raw_gap_after_us\":%llu,\"prepare_ae_valid\":%d,\"prepare_ae_video_iso\":%u,\"prepare_ae_still_iso\":%u,\"prepare_ae_shutter_bits\":%u,\"prepare_failure_code')
 s=once(s,'atomic_load(&S.gain_missing), atomic_load(&x2v_prepare_error),','atomic_load(&S.gain_missing),X2V_CAPTURE_FAULT_DIAGNOSTICS,atomic_load(&x2v_raw_before_id),atomic_load(&x2v_raw_after_id),(unsigned long long)atomic_load(&x2v_raw_before_us),(unsigned long long)atomic_load(&x2v_raw_after_us),atomic_load(&x2v_prepare_ae_valid),x2v_prepare_ae[0],x2v_prepare_ae[1],x2v_prepare_ae[2], atomic_load(&x2v_prepare_error),')
 p.write_text(s);diagpatch.append(''.join(difflib.unified_diff(before.splitlines(True),s.splitlines(True),fromfile='capture/01-writer-error/'+str(fps)+'/resident.c',tofile='capture/'+str(fps)+'/resident.c')))
(H/'05-first-fault-diagnostics.patch').write_text(''.join(diagpatch))
# Existing accepted compile/link recipes; replace only resident.o.
recipe=json.loads((BASE/'capture-build.json').read_text())['commands'];commands=[];outputs=[]
for fps in [24,25,30]:
 source=BASE/str(fps)/'resident.c';cc=next(c.copy() for c in recipe if '-c' in c and c[-3]==str(source));oldobj=cc[-1];cc[-3]=str(H/str(fps)/'resident.c');cc[-1]=str(H/str(fps)/'resident.o');at=cc.index('-I');cc[at:at]=['-DX2V_CAPTURE_FAULT_DIAGNOSTICS=1','-I',str(H),'-I',str(source.parent)]
 ld=next(c.copy() for c in recipe if '-shared' in c and c[-1]==str(BASE/str(fps)/f'libx2v_vot{fps}_motion_20261117a.so'));ld=[cc[-1] if x==oldobj else x for x in ld];ld[-1]=str(H/str(fps)/f'libx2v_vot{fps}_writerfix_20261117.so')
 for cmd in [cc,ld]:
  r=subprocess.run(cmd,capture_output=True,text=True);assert not r.returncode,r.stdout+r.stderr;commands.append(cmd)
 outputs.append(dict(fps=fps,path=ld[-1],sha256=hashlib.sha256(Path(ld[-1]).read_bytes()).hexdigest(),only_recompiled='resident.c'))
(H/'build-receipt.json').write_text(json.dumps(dict(camera_operations=False,installed=False,diagnostics_enabled=True,outputs=outputs,commands=commands),indent=2)+'\n')
print(json.dumps(outputs,indent=2))
# Third, independent teardown-window boundary fix. Native full_press itself
# already drops released presses; this protects other queued/native still callers.
p=R/'native-video/experimental/capture-entry-20261117c/capture_entry.c';s=p.read_text();s=once(s,'if(!owned_source() || !x2v_session_guard || !x2v_session_guard() || !self)return 0;','if(!owned_source() || !x2v_session_guard || !self)return 0;')
s=once(s,'     * Group 0/Max during normal photo prewarm must pass unchanged. */','     * Group 0/Max during normal photo prewarm must pass unchanged.\n     * Release only relinquishes graph ownership; it does not remove group13.\n     * Protect queued still requests until native teardown actually changes it. */')
(H/'03-capture-release-window.patch').write_text(write_candidate(p,H/'entry/capture_entry.c',s))
old=json.loads((R/'native-video/experimental/capture-entry-20261117c/build-receipt.json').read_text())['commands'];cc=old[0].copy();oldobj=cc[-1];cc[-3]=str(H/'entry/capture_entry.c');cc[-1]=str(H/'entry/capture_entry.o');ld=[cc[-1] if x==oldobj else x for x in old[1]];ld[-1]=str(H/'entry/libx2v_capture_entry_releasefix_20261117.so')
for c in [cc,ld]:
 r=subprocess.run(c,capture_output=True,text=True);assert not r.returncode,r.stderr;commands.append(c)
outputs.append(dict(path=ld[-1],sha256=hashlib.sha256(Path(ld[-1]).read_bytes()).hexdigest(),only_recompiled='capture_entry.c'))
(H/'build-receipt.json').write_text(json.dumps(dict(camera_operations=False,installed=False,diagnostics_enabled=True,outputs=outputs,commands=commands),indent=2)+'\n')
# Fourth patch: serialize counter edges through actual backend lifecycle.
p=H/'gui/main.qml';original=p.read_text();s=original
s=once(s,'        if (result.press) root.shutterTrigger("forwarded", {count: result.count, edges: result.edges});','        if (result.press) root.queueShutterEdges(result.edges, askedPid, askedEpoch);')
s=once(s,'    function resetShutterCounter() {\n        shutterEpoch++;','    function resetShutterCounter() {\n        root.cancelShutterSequence("source");\n        shutterEpoch++;')
s=once(s,'        root.cancelPendingExposureRecord("profile");','        root.cancelShutterSequence("profile");\n        root.cancelPendingExposureRecord("profile");')
s=once(s,'            if (!value) root.cancelPendingExposureRecord("mode");','            if (!value) { root.cancelShutterSequence("mode"); root.cancelPendingExposureRecord("mode"); }')
s=once(s,'        function stop() {\n            var waiting', '        function stop() {\n            if (!root.shutterSequenceDispatch) root.cancelShutterSequence("stop");\n            var waiting')
marker='    Timer { interval: 30; repeat: true; running: rec.session === "up"; onTriggered: root.pollShutter() }'
queue='''    // Each physical edge is consumed only after the preceding start/stop has
    // reached its real backend phase. Bounded count, no repeated toggles in one
    // event turn and no replay across a source epoch or explicit cancellation.
    property int shutterQueuedEdges: 0
    property int shutterQueuePid: 0
    property int shutterQueueEpoch: 0
    property string shutterAwait: ""
    property double shutterActionDeadline: 0
    property bool shutterSequenceDispatch: false
    function cancelShutterSequence(reason) {
        var waitingExposure = shutterAwait === "start" && root.pendingRecordAfterExposure !== null;
        shutterQueuedEdges = 0; shutterAwait = ""; shutterActionDeadline = 0;
        shutterQueuePid = 0; shutterQueueEpoch = 0;
        if (waitingExposure) root.cancelPendingExposureRecord("shutter_" + reason);
    }
    function queueShutterEdges(edges, pid, epoch) {
        if (!Number.isInteger(edges) || edges <= 0 || pid !== publishedSourcePid || epoch !== shutterEpoch)
            return false;
        if (shutterQueuedEdges + edges > 32) {
            root.cancelShutterSequence("overflow");
            recorder.stop();
            root.uiLog("shutter_queue_cancelled", {reason:"overflow"});
            return false;
        }
        shutterQueuePid = pid; shutterQueueEpoch = epoch;
        shutterQueuedEdges += edges;
        root.drainShutterEdges();
        return true;
    }
    function drainShutterEdges() {
        if (!shutterQueuedEdges && !shutterAwait) return;
        if (shutterQueuePid !== publishedSourcePid || shutterQueueEpoch !== shutterEpoch ||
                !recorder.videoMode || rec.session !== "up" || !rec.backendReady || modeTransition.active) {
            root.cancelShutterSequence("context"); return;
        }
        if (shutterAwait) {
            if (Date.now() >= shutterActionDeadline) {
                root.cancelShutterSequence("timeout"); recorder.stop();
                root.uiLog("shutter_queue_cancelled", {reason:"timeout"}); return;
            }
            if (shutterAwait === "start") {
                if (rec.phase === "recording") shutterAwait = "";
                else if (["idle","saved","error"].indexOf(rec.phase) >= 0 &&
                         !bodyKeys.startCommandPending && !root.pendingRecordAfterExposure) {
                    root.cancelShutterSequence("start_cancelled"); return;
                } else return;
            } else {
                if (rec.phase === "error") { root.cancelShutterSequence("stop_error"); return; }
                if (["idle","saved"].indexOf(rec.phase) >= 0) shutterAwait = "";
                else return;
            }
        }
        if (!shutterQueuedEdges) return;
        var stopping = rec.phase === "recording" || recorder.stopNeedsRetry === true;
        shutterQueuedEdges--;
        shutterSequenceDispatch = true;
        var accepted = root.shutterTrigger("forwarded", {queued: true, remaining:shutterQueuedEdges});
        shutterSequenceDispatch = false;
        if (!accepted) { root.cancelShutterSequence("rejected"); return; }
        shutterAwait = stopping ? "stop" : "start";
        shutterActionDeadline = Date.now() + (stopping ? 45000 : 12000);
    }
    Timer { interval: 30; repeat: true; running: rec.session === "up"; onTriggered: { root.pollShutter(); root.drainShutterEdges(); } }'''
s=once(s,marker,queue)
p.write_text(s)
(H/'04-shutter-edge-sequence.patch').write_text(''.join(difflib.unified_diff(original.splitlines(True),s.splitlines(True),fromfile='capture/02-exposure-record-intent/gui/main.qml',tofile='capture/gui/main.qml')))
# Include companion headers in the portable patch and receipt the final GUI.
patch=H/'01-writer-error.patch'
patch.write_text(patch.read_text()+''.join(''.join(difflib.unified_diff([], (H/name).read_text().splitlines(True),fromfile='/dev/null',tofile='capture/'+name)) for name in ['writer_failure.h','capture_fault_diag.h']))
r=json.loads((H/'build-receipt.json').read_text());r['gui_files']={str(f.relative_to(H)):hashlib.sha256(f.read_bytes()).hexdigest() for f in (H/'gui').glob('*')};(H/'build-receipt.json').write_text(json.dumps(r,indent=2)+'\n')
