// Input is shipped QML function bodies extracted by replay.py.
const assert = require('node:assert/strict');
const vm = require('node:vm');
const clean = () => {};
const control = vm.createContext({});
vm.runInContext(fragments.controller,control);
function fixture() {
    let now=100000;
    const Camera={focus_mode:4,focus_area:2,object_detection:0,focus_point:4,
        touch_tracking:false,arbitrary_tracking:false,find_focus_active:false,
        find_focus_extended_active:false,start_session_active:false,stop_session_active:false,af_status:1};
    const vmState={inSession:false,isAfDisabledByFocusRingInMf:false};
    const tracker=vm.createContext({Camera,Date:{now:()=>now},Control:control,viewModel:vmState,
        HblmTypes:{E_AutoFocusStatus_RunningCont:3},nativeState:{},expectedSourcePid:0,
        rawFrameCount:0,trialEnabled:true,videoMode:true,sharedMl:true,navigationContext:'navigation',
        settingsOwned:false,prefId:'',staleTargetSuppressed:false,quietToken:'',ownsInput:false});
    tracker.root=tracker;
    vm.runInContext(fragments.snapshot+'\n'+fragments.trackerReturn,tracker);
    const gui=vm.createContext({Date:{now:()=>now},Qt:{callLater:clean},FileRequests:{
        read:(key,url,done)=>{gui.readCallback=done;return true;}},
        resetRawExposure:clean,cancelPendingExposureRecord:clean,resetShutterCounter:clean,
        reviewSix:clean,uiLog:clean,followDisplay:clean,checkPhocus:clean,
        nativeShutter:false,votState:{},votQuietToken:'',votPendingFrame:null,
        publishedSourcePid:0,publishedRawFrames:0,afLastPositiveSourcePid:0,afWriteGeneration:0,
        afQuietObservation:null,afAuditAt:0,votRecoveryHold:false,afContextWritten:'navigation',
        lastAfContext:'navigation',afContextInFlight:null,modeTransition:{active:false,observe:clean},
        recorder:{videoMode:true},liveviewLoader:{item:{touchTracking:tracker,viewModel:vmState}},
        stockState:()=>'liveview',videoMenuPending:false,videoGallery:{visible:false},
        settingsOpen:false,drive:{driveVisible:false},afNavigationUntil:0,
        profileSelection:{find:()=>true,selectedProfileId:'live'},fresh:true,backendReady:true,usbHold:false,
        uptime:0,seenAt:0,phase:'idle',mode:'video',session:'up',frames:0,seconds:0,bootPending:false,
        detail:'',profileId:'live',pumpAfContext:clean});
    gui.root=gui;
    gui.rec=gui;
    vm.runInContext([fragments.apply,'function pidChange() '+fragments.change,
        fragments.desired,fragments.audit,fragments.write].join('\n'),gui);
    function receive(pid,ready=true,ms=500) {
        now+=ms;
        const old=gui.publishedSourcePid;
        gui.apply({schema:1,fresh:true,uptime:Math.floor(now/1000),profile_id:'live',
            raw_total:Math.floor(now/40),source_pid:pid,backend_ready:ready});
        if (old!==gui.publishedSourcePid) gui.pidChange();
        tracker.expectedSourcePid=gui.publishedSourcePid;
        tracker.rawFrameCount=gui.publishedRawFrames;
        tracker.nativeState={servicePid:pid,observedAt:now,epoch:'vot/'+pid+'/100/1',backendReady:true};
    }
    receive(42);
    gui.votRecoveryHold=true;
    function tick() {
        receive(42);
        gui.reconcileAfContext();
        gui.writeAfContext();
    }
    function poll() {for (let i=0;i<4;i++)tick();return gui.lastAfContext}
    return {Camera,tracker,gui,receive,tick,poll};
}
let result={};
for (const pid of [42,43]) {
    const {gui,Camera,receive}=fixture();
    Camera.touch_tracking=true;
    Camera.stop_session_active=true;
    receive(42,false);
    receive(pid);
    gui.writeAfContext();
    result[pid===42?'same_pid_reappeared_with_stale_target':'new_pid']=gui.lastAfContext;
}
result.idle_after_1500ms=fixture().poll();
for(const name of ['stop_session_active','find_focus_active','find_focus_extended_active','start_session_active','af_status']){
    const {Camera,poll}=fixture();
    delete Camera[name];
    result['unknown_'+name]=poll();
}
for(const [field,value] of Object.entries({touch_tracking:true,stop_session_active:true,
    arbitrary_tracking:true,focus_mode:8,af_status:3,focus_point:0xc0000000})){
    const {Camera,poll}=fixture();
    Camera[field]=value;
    result['block_'+field]=poll();
}
for(const race of ['steady','menu','new_owner','generation','ownership','pid_gap']){
    const {gui,tracker,tick,receive}=fixture();
    gui.votRecoveryHold=false;
    gui.lastAfContext=gui.afContextWritten='viewfinder';
    tick();
    if(race==='menu')gui.settingsOpen=true;
    if(race==='new_owner')receive(43);
    if(race==='generation')gui.afWriteGeneration++;
    if(race==='ownership')tracker.ownsInput=true;
    if(race==='pid_gap'){receive(42,false);receive(42);}
    gui.readCallback(0,'navigation');
    result['audit_rewrote_'+race]=gui.afContextWritten==='';
}
assert.equal(result.idle_after_1500ms,'viewfinder');
assert.equal(result.new_pid,'viewfinder');
for (const [k,v] of Object.entries(result)) {
    if (k.startsWith('block_'))assert.equal(v,'navigation',k);
    if (k.startsWith('audit_rewrote_') && !k.endsWith('pid_gap'))assert.equal(v,k.endsWith('steady'),k);
    if (fragments.change.includes('afLastPositiveSourcePid')) {
        if(k.startsWith('unknown_') || k.startsWith('same_pid'))assert.equal(v,'navigation',k);
        if(k.endsWith('pid_gap'))assert.equal(v,false,k);
    }
}
console.log(JSON.stringify(result));
