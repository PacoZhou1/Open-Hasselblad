#!/usr/bin/env python3
"""Prepare isolated AF review candidates from the verified 17f/11g sources."""
from pathlib import Path
import hashlib
import shutil

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[3]
GUI=ROOT/'releases/x2v-20261117f-startup-fixes/files/blackbox/x2v-native-20261011/gui-tracking-20261117q'
OBSERVER=ROOT/'native-video/experimental/x2v-touch-tracking-20261110/click-integration/handoff-a-observer'

def replace_once(text,old,new):
    if text.count(old)!=1:raise RuntimeError('expected one match: '+old[:100])
    return text.replace(old,new)

text=(GUI/'VideoTouchTracking.qml').read_text()
text=replace_once(text,
'''    property bool videoMode: false
    property string navigationContext: "navigation"''',
'''    property bool videoMode: false
    // The active video session owns the retained liveview ML child graph.
    property bool sharedMl: false
    property string navigationContext: "navigation"''')
text=replace_once(text,
'''        return {enabled:trialEnabled,video:videoMode,context:navigationContext,''',
'''        return {enabled:trialEnabled,video:videoMode,sharedMl:sharedMl,context:navigationContext,''')
text=replace_once(text,
'''        lease=result.state;
        if (event.type==="tap" && !Control.hasLease(lease) && result.effects.length===0)''',
'''        lease=result.state;
        // An abnormal release has no native stop ACK. Fence the watcher into
        // navigation before unclaim can publish a normal viewfinder context.
        result.effects.forEach(function(e) {
            if (e.type==="recovery_required") { e.guiAt=Date.now();root.controlEvent(e.type,e); }
        });
        if (event.type==="tap" && !Control.hasLease(lease) && result.effects.length===0)''')
text=replace_once(text,
'''        result.effects.forEach(function(e) {
            e.guiAt=Date.now();
            if (e.type==="claim") root.ownerChanged();''',
'''        result.effects.forEach(function(e) {
            if (e.type==="recovery_required") return; // already fenced above
            e.guiAt=Date.now();
            if (e.type==="claim") root.ownerChanged();''')
(HERE/'VideoTouchTracking.qml').write_text(text)

text=(GUI/'main.qml').read_text()
text=replace_once(text,
'''            item.touchTracking.videoMode=Qt.binding(function() { return recorder.videoMode && rec.session==="up"; });''',
'''            item.touchTracking.videoMode=Qt.binding(function() { return recorder.videoMode && rec.session==="up"; });
            // 17f sessions for these profiles install the matching shared ML
            // child guard; do not apply this policy to other video sources.
            item.touchTracking.sharedMl=Qt.binding(function() {
                return rec.backendReady && rec.session==="up" && root.publishedSourcePid>0 &&
                    (rec.profileId==="raw_3920_2946_24" || rec.profileId==="raw_3920_2946_25" || rec.profileId==="raw_3920_2946_30");
            });''')
text=replace_once(text,
'''    property string lastAfContext: ""
    Connections {''',
'''    // lastAfContext is the desired GUI state; afContextWritten is only
    // advanced after the single in-flight write is read back successfully.
    property string lastAfContext: ""
    property string afContextWritten: ""
    property var afContextInFlight: null
    property double afContextStartedAt: 0
    property double afContextRetryAt: 0
    Connections {''')
text=replace_once(text,
'''    function writeAfContext() {
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        var baseContext=desiredAfContext();
        // H mode/navigation handoff always wins, including while VOT drains.
        var context=baseContext==="viewfinder" && tracker && tracker.ownsInput ? "tracking:"+tracker.ownerToken : baseContext;
        if (context === lastAfContext) return;
        var xhr = new XMLHttpRequest();
        xhr.open("PUT", "file:///tmp/x2v-product/af-context");
        xhr.send(context);
        lastAfContext = context;
    }
''',
'''    function writeAfContext() {
        var tracker=liveviewLoader.item ? liveviewLoader.item.touchTracking : null;
        var baseContext=desiredAfContext();
        // Navigation/recovery wins even while an old target is draining.
        var context=baseContext==="viewfinder" && tracker && tracker.ownsInput ? "tracking:"+tracker.ownerToken : baseContext;
        if (context!==lastAfContext) lastAfContext=context;
        root.pumpAfContext();
    }
    function pumpAfContext() {
        if (root.afContextInFlight) {
            if (Date.now()-root.afContextStartedAt<2000) return;
            // Retry only after aborting the previous request: a second PUT
            // must never overlap an earlier request that can still finish.
            var expired=root.afContextInFlight;
            try { expired.abort(); }
            catch (error) { root.uiLog("af_context_abort_failed",{context:root.lastAfContext});return; }
            if (root.afContextInFlight===expired) {
                expired.onreadystatechange=null;root.afContextInFlight=null;root.afContextStartedAt=0;
                root.afContextRetryAt=Date.now()+250;
                root.uiLog("af_context_timeout",{context:root.lastAfContext});
            }
            return;
        }
        if (!root.lastAfContext || root.lastAfContext===root.afContextWritten ||
            Date.now()<root.afContextRetryAt) return;
        var sent=root.lastAfContext;
        var url="file:///tmp/x2v-product/af-context";
        var put=new XMLHttpRequest();
        root.afContextInFlight=put;root.afContextStartedAt=Date.now();
        function finish(request,ok) {
            if (root.afContextInFlight!==request) return;
            request.onreadystatechange=null;
            root.afContextInFlight=null;root.afContextStartedAt=0;
            if (ok) { root.afContextWritten=sent;root.afContextRetryAt=0; }
            else { root.afContextRetryAt=Date.now()+250;root.uiLog("af_context_io_failure",{context:sent}); }
            Qt.callLater(function() { root.writeAfContext(); });
        }
        put.onreadystatechange=function() {
            if (put.readyState!==4 || root.afContextInFlight!==put) return;
            put.onreadystatechange=null;
            if (put.status!==0 && put.status!==200) { finish(put,false);return; }
            // Qt local-file status 0 may be either success or failure; verify
            // the bytes before counting this write as published.
            var get=new XMLHttpRequest();
            root.afContextInFlight=get;root.afContextStartedAt=Date.now();
            get.onreadystatechange=function() {
                if (get.readyState!==4 || root.afContextInFlight!==get) return;
                finish(get,(get.status===0 || get.status===200) && String(get.responseText||"").trim()===sent);
            };
            try { get.open("GET",url);get.send(); }
            catch (error) { finish(get,false); }
        };
        try { put.open("PUT",url);put.send(sent); }
        catch (error) { finish(put,false); }
    }
''')
(HERE/'main.qml').write_text(text)

text=(GUI/'TouchTrackingController.js').read_text()
text=replace_once(text,
'''        region:null, acquired:false, progressSeq:-1, progressAt:0, mlOwned:false, afOwned:false, stopSent:false,''',
'''        region:null, acquired:false, progressSeq:-1, progressAt:0, mlOwned:false, mlShared:false, afOwned:false, stopSent:false,''')
text=replace_once(text,
'''            s.phase="claiming"; s.point=event.point; s.epoch=c.epoch;
            s.fromSuppressed=''',
'''            s.phase="claiming"; s.point=event.point; s.epoch=c.epoch;
            s.mlShared=c.sharedMl===true;
            s.fromSuppressed=''')
text=replace_once(text,
'''    if (s.phase==="releasing" && !c.inSession && !c.afCommandBusy) {
        s.afOwned=false;
        if (s.reason==="user_preference") {
            if (s.userValue===false && s.mlOwned && !s.stopSent) {''',
'''    if (s.phase==="releasing" && !c.inSession && !c.afCommandBusy) {
        s.afOwned=false;
        // Warming a shared video graph does not confer teardown ownership.
        // AF and target readbacks still gate the normal unclaim below.
        var exclusiveMl=s.mlOwned && !(c.video && s.mlShared===true);
        if (s.reason==="user_preference") {
            if (s.userValue===false && exclusiveMl && !s.stopSent) {''')
text=replace_once(text,
'''            } else if (s.userValue!==false || !s.mlOwned ||
                (!c.mlRunning && !c.workerActive && c.lifecycleSeq>s.stopSeq)) {''',
'''            } else if (s.userValue!==false || !exclusiveMl ||
                (!c.mlRunning && !c.workerActive && c.lifecycleSeq>s.stopSeq)) {''')
text=replace_once(text,
'''            if (s.mlOwned && !s.stopSent) {
                s.stopSent=true; s.stopSeq=c.lifecycleSeq;
                out.push({type:"stop_ml"});
            } else if (!s.mlOwned || (!c.mlRunning && !c.workerActive && c.lifecycleSeq>s.stopSeq)) {''',
'''            if (exclusiveMl && !s.stopSent) {
                s.stopSent=true; s.stopSeq=c.lifecycleSeq;
                out.push({type:"stop_ml"});
            } else if (!exclusiveMl || (!c.mlRunning && !c.workerActive && c.lifecycleSeq>s.stopSeq)) {''')
(HERE/'TouchTrackingController.js').write_text(text)

text=(OBSERVER/'observer-g/vot_native_observer_g.c').read_text()
text=replace_once(text,'#include "../packet-layout-corrected/vot_packet.h"','#include "vot_packet.h"')
text=replace_once(text,
'''static _Atomic unsigned pending_seed_tag,last_native_frame,seed_frame_floor;''',
'''static _Atomic unsigned pending_seed_order,last_native_frame,seed_frame_floor;
// Local monotonic request identity; native response has only an 8-bit id.
static _Atomic unsigned control_serial,control_order[256];''')
text=replace_once(text,
'''if(name&&!strcmp(name,"ml_main_cam_vot_ind")){atomic_store(&callback_bound,0);atomic_store(&pending_seed_tag,0);atomic_store(&last_native_frame,0);atomic_fetch_add(&subscription_generation,1);atomic_store(&ind_handle,(uintptr_t)*out);pthread_once(&once,begin);}''',
'''if(name&&!strcmp(name,"ml_main_cam_vot_ind")){atomic_store(&callback_bound,0);atomic_store(&pending_seed_order,0);atomic_store(&last_native_frame,0);for(unsigned i=0;i<256;i++)atomic_store(&control_order[i],0);atomic_fetch_add(&subscription_generation,1);atomic_store(&ind_handle,(uintptr_t)*out);pthread_once(&once,begin);}''')
text=replace_once(text,
''' unsigned seed_tag=scope&&vot_seed_request(data,n)?(unsigned)((unsigned char*)data)[8]+1:0;
 if(seed_tag)atomic_store(&pending_seed_tag,seed_tag);
 if(scope){''',
''' unsigned seed_tag=scope&&vot_seed_request(data,n)?(unsigned)((unsigned char*)data)[8]+1:0;
 unsigned order=scope?atomic_fetch_add(&control_serial,1)+1:0;
 if(scope)atomic_store(&control_order[((unsigned char*)data)[8]],order);
 if(seed_tag)atomic_store(&pending_seed_order,order);
 if(scope){''')
text=replace_once(text,
''' if(rc&&seed_tag)atomic_compare_exchange_strong(&pending_seed_tag,&seed_tag,0);''',
''' if(rc&&scope&&order){
  unsigned expected=order;
  atomic_compare_exchange_strong(&control_order[((unsigned char*)data)[8]],&expected,0);
  if(seed_tag){expected=order;atomic_compare_exchange_strong(&pending_seed_order,&expected,0);}
 }''')
text=replace_once(text,
'''  unsigned tag=atomic_load(&pending_seed_tag);
  if(tag&&vot_seed_ack(data,*n,tag)){
   atomic_store(&seed_frame_floor,atomic_load(&last_native_frame));
   atomic_fetch_add(&seed_counter,1);atomic_store(&pending_seed_tag,0);
  } else if(tag)atomic_store(&pending_seed_tag,0);
  if(!atomic_flag_test_and_set_explicit(&slot_lock,memory_order_acquire)){memcpy(slot.ack,data,16);slot.ack_ns=mono_ns();slot.ack_seq++;atomic_flag_clear_explicit(&slot_lock,memory_order_release);}}
 if((uintptr_t)h==atomic_load(&rsp_handle)&&(rc||!data||!n||*n<16))atomic_store(&pending_seed_tag,0);''',
'''  unsigned order=atomic_load(&control_order[((unsigned char*)data)[8]]);
  unsigned pending=atomic_load(&pending_seed_order);
  // The ACK must correspond to the still-pending observed seed request.
  // Unrelated ACKs and uncorrelated transport errors preserve pending state.
  if(order && pending==order){
   unsigned expected=order;
   if(atomic_compare_exchange_strong(&pending_seed_order,&expected,0) &&
      vot_seed_ack(data,*n,(unsigned)((unsigned char*)data)[8]+1)){
    atomic_store(&seed_frame_floor,atomic_load(&last_native_frame));
    atomic_fetch_add(&seed_counter,1);
   }
  }
  if(!atomic_flag_test_and_set_explicit(&slot_lock,memory_order_acquire)){memcpy(slot.ack,data,16);slot.ack_ns=mono_ns();slot.ack_seq++;atomic_flag_clear_explicit(&slot_lock,memory_order_release);}}''')
text=replace_once(text,
''' unsigned seed,subscription;unsigned char ack[16],request[40];unsigned ack_seq,request_seq;
 uint64_t ack_ns,request_ns;''',
''' unsigned seed,subscription;unsigned char ack[16],request[40];unsigned ack_seq,request_seq;
 uint64_t ack_ns,request_ns;
 // Preserve raw ACKs independently of the newest ordered lifecycle status.
 unsigned status_seq,status_subscription,status_order;unsigned char status_valid,status_value;''')
text=replace_once(text,
''' unsigned seed=0,ack_seq=0,request_seq=0,subscription=0;int status=0;uint64_t last_rx=0;''',
''' unsigned seed=0,ack_seq=0,request_seq=0,subscription=0,status_seq=0;int status=0;uint64_t last_rx=0;''')
text=replace_once(text,
'''  if(slot.ack_seq!=ack_seq){ack_seq=slot.ack_seq;memcpy(ack,slot.ack,16);ack_ns=slot.ack_ns;
   if(!vot_u32(ack+12)){status=ack[9];lifecycle++;}}
  if(slot.request_seq!=request_seq)''',
'''  if(slot.ack_seq!=ack_seq){ack_seq=slot.ack_seq;memcpy(ack,slot.ack,16);ack_ns=slot.ack_ns;}
  if(slot.status_subscription==subscription && slot.status_seq!=status_seq){
   status_seq=slot.status_seq;status=slot.status_value;lifecycle++;
  }
  if(slot.request_seq!=request_seq)''')
text=replace_once(text,
'''int duss_ps_msg_receive(void *h,int timeout,void *data,uint32_t *n) {''',
'''/* Caller holds slot_lock. Raw responses are always recorded. Lifecycle
 * updates compare local monotonic order only when both ACKs can be attributed
 * to requests observed in this subscription. Unknown ACKs preserve the
 * original arrival-order behavior; never order 8-bit ids modulo 256. */
static void observe_ack_locked(const unsigned char *data) {
 memcpy(slot.ack,data,16);slot.ack_ns=mono_ns();slot.ack_seq++;
 if(vot_u32(data+12))return; // native error remains visible in raw ACK
 unsigned order=atomic_load(&control_order[data[8]]);
 unsigned sub=atomic_load(&subscription_generation);
 if(slot.status_subscription!=sub){slot.status_subscription=sub;slot.status_valid=0;}
 if(!order){slot.status_valid=0;slot.status_value=data[9];slot.status_seq++;return;}
 if(!slot.status_valid || order>=slot.status_order){
  slot.status_valid=1;slot.status_order=order;slot.status_value=data[9];slot.status_seq++;
 }
}
int duss_ps_msg_receive(void *h,int timeout,void *data,uint32_t *n) {''')
text=replace_once(text,
'''  if(!atomic_flag_test_and_set_explicit(&slot_lock,memory_order_acquire)){memcpy(slot.ack,data,16);slot.ack_ns=mono_ns();slot.ack_seq++;atomic_flag_clear_explicit(&slot_lock,memory_order_release);}}''',
'''  if(!atomic_flag_test_and_set_explicit(&slot_lock,memory_order_acquire)){observe_ack_locked(data);atomic_flag_clear_explicit(&slot_lock,memory_order_release);}}''')

# Keep control ACKs out of the packet/publisher try-lock. The lifecycle is a
# single CAS snapshot ordered by observed request identity; a bounded atomic
# mailbox keeps a coherent newest raw diagnostic ACK, independently of frames.
text=replace_once(text,
'''static _Atomic unsigned control_serial,control_order[256];''',
'''static _Atomic unsigned control_serial,control_order[256];
#define ACK_MAILBOX_SIZE 64u
struct ack_cell { _Atomic unsigned busy,seq; _Atomic uint64_t lo,hi,ns; };
static struct ack_cell ack_mailbox[ACK_MAILBOX_SIZE];
static _Atomic unsigned ack_mailbox_serial,ack_mailbox_drops;
// 24 bits subscription, 32 bits observed request serial, 8 bits status.
static _Atomic uint64_t lifecycle_word;''')
text=replace_once(text,
''' unsigned seed=0,ack_seq=0,request_seq=0,subscription=0,status_seq=0;int status=0;uint64_t last_rx=0;''',
''' unsigned seed=0,ack_seq=0,request_seq=0,subscription=0;int status=0;uint64_t last_rx=0,seen_lifecycle=0;''')
text=replace_once(text,
'''   subscription=current_subscription;status=0;have_frame=0;ordered_seq=0;last_rx=0;last_seed=0;lifecycle++;''',
'''   subscription=current_subscription;status=0;seen_lifecycle=0;have_frame=0;ordered_seq=0;last_rx=0;last_seed=0;lifecycle++;''')
text=replace_once(text,
'''  if(slot.ack_seq!=ack_seq){ack_seq=slot.ack_seq;memcpy(ack,slot.ack,16);ack_ns=slot.ack_ns;}
  if(slot.status_subscription==subscription && slot.status_seq!=status_seq){
   status_seq=slot.status_seq;status=slot.status_value;lifecycle++;
  }
  if(slot.request_seq!=request_seq){request_seq=slot.request_seq;memcpy(request,slot.request,40);request_ns=slot.request_ns;}
  atomic_flag_clear_explicit(&slot_lock,memory_order_release);
  if(packet_subscription!=subscription)bytes=0;''',
'''  if(slot.request_seq!=request_seq){request_seq=slot.request_seq;memcpy(request,slot.request,40);request_ns=slot.request_ns;}
  atomic_flag_clear_explicit(&slot_lock,memory_order_release);
  read_ack_snapshot(ack,&ack_ns,&ack_seq);
  uint64_t current_lifecycle=atomic_load_explicit(&lifecycle_word,memory_order_acquire);
  if((current_lifecycle>>40)==((uint64_t)subscription&0xffffffu) && current_lifecycle!=seen_lifecycle){
   seen_lifecycle=current_lifecycle;status=(int)(current_lifecycle&0xffu);lifecycle++;
  }
  if(packet_subscription!=subscription)bytes=0;''')
text=replace_once(text,
'''static double wall_ms(void) { struct timespec t;clock_gettime(CLOCK_REALTIME,&t);return (double)t.tv_sec*1000+t.tv_nsec/1e6; }''',
'''static double wall_ms(void) { struct timespec t;clock_gettime(CLOCK_REALTIME,&t);return (double)t.tv_sec*1000+t.tv_nsec/1e6; }
static void read_ack_snapshot(unsigned char out[16],uint64_t *when,unsigned *last) {
 unsigned newest=atomic_load(&ack_mailbox_serial);
 for(unsigned i=0;i<ACK_MAILBOX_SIZE && newest>i;i++){
  unsigned id=newest-i;if(id<=*last)break;
  struct ack_cell *c=&ack_mailbox[(id-1)%ACK_MAILBOX_SIZE];
  if(atomic_load(&c->seq)!=id)continue;
  uint64_t lo=atomic_load(&c->lo);
  uint64_t hi=atomic_load(&c->hi);
  uint64_t ns=atomic_load(&c->ns);
  if(atomic_load(&c->seq)!=id)continue;
  memcpy(out,&lo,8);memcpy(out+8,&hi,8);*when=ns;*last=id;return;
 }
}''')
text=replace_once(text,
'''/* Caller holds slot_lock. Raw responses are always recorded. Lifecycle
 * updates compare local monotonic order only when both ACKs can be attributed
 * to requests observed in this subscription. Unknown ACKs preserve the
 * original arrival-order behavior; never order 8-bit ids modulo 256. */
static void observe_ack_locked(const unsigned char *data) {
 memcpy(slot.ack,data,16);slot.ack_ns=mono_ns();slot.ack_seq++;
 if(vot_u32(data+12))return; // native error remains visible in raw ACK
 unsigned order=atomic_load(&control_order[data[8]]);
 unsigned sub=atomic_load(&subscription_generation);
 if(slot.status_subscription!=sub){slot.status_subscription=sub;slot.status_valid=0;}
 if(!order){slot.status_valid=0;slot.status_value=data[9];slot.status_seq++;return;}
 if(!slot.status_valid || order>=slot.status_order){
  slot.status_valid=1;slot.status_order=order;slot.status_value=data[9];slot.status_seq++;
 }
}''',
'''/* ACK publication is independent of the frame slot's try-lock. No waiting
 * on packet copies or the publisher is introduced into the native path. */
static void observe_ack(const unsigned char *data,unsigned order) {
 unsigned id=atomic_fetch_add(&ack_mailbox_serial,1)+1;
 struct ack_cell *c=&ack_mailbox[(id-1)%ACK_MAILBOX_SIZE];unsigned free=0;
 if(atomic_compare_exchange_strong(&c->busy,&free,1)){
  uint64_t lo,hi;memcpy(&lo,data,8);memcpy(&hi,data+8,8);
  atomic_store(&c->seq,0);
  atomic_store(&c->lo,lo);atomic_store(&c->hi,hi);
  atomic_store(&c->ns,mono_ns());
  atomic_store(&c->seq,id);atomic_store(&c->busy,0);
 }else atomic_fetch_add(&ack_mailbox_drops,1); // extreme 64-way same-slot contention
 if(vot_u32(data+12))return; // raw error retained, not a successful lifecycle
 unsigned sub=atomic_load(&subscription_generation)&0xffffffu;
 uint64_t next=((uint64_t)sub<<40)|((uint64_t)order<<8)|data[9];
 uint64_t old=atomic_load_explicit(&lifecycle_word,memory_order_relaxed);
 for(;;){
  unsigned prior_order=(unsigned)((old>>8)&0xffffffffu);
  if((old>>40)==sub && order && prior_order && order<prior_order)break;
  if(atomic_compare_exchange_weak_explicit(&lifecycle_word,&old,next,memory_order_release,memory_order_relaxed))break;
 }
}''')
text=replace_once(text,
'''  if(!atomic_flag_test_and_set_explicit(&slot_lock,memory_order_acquire)){observe_ack_locked(data);atomic_flag_clear_explicit(&slot_lock,memory_order_release);}}''',
'''  observe_ack(data,order);}''')
text=replace_once(text,
r'''\"ackError\":%u,\"ackMonotonicNs\":%llu''',
r'''\"ackError\":%u,\"ackMailboxDropCount\":%u,\"ackMonotonicNs\":%llu''')
text=replace_once(text,
'''   lifecycle,status,vot_u32(ack+12),(unsigned long long)ack_ns,(unsigned long long)request_ns,''',
'''   lifecycle,status,vot_u32(ack+12),atomic_load(&ack_mailbox_drops),(unsigned long long)ack_ns,(unsigned long long)request_ns,''')
(HERE/'vot_native_observer_review.c').write_text(text)
shutil.copy2(OBSERVER/'packet-layout-corrected/vot_packet.h',HERE/'vot_packet.h')
shutil.copy2(OBSERVER/'observer-g/versions.map',HERE/'versions.map')
for name in ('VideoTouchTracking.qml','main.qml','TouchTrackingController.js','vot_native_observer_review.c','vot_packet.h','versions.map'):
    print(hashlib.sha256((HERE/name).read_bytes()).hexdigest(),name)
