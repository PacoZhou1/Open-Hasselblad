// src = unmodified functions/expressions taken from A9, with stub QML bindings.
const vm=require('node:vm'), assert=require('node:assert/strict');
const noop=()=>{};
function env(code,props={}) {
    const obj=vm.createContext(props);
    obj.root=obj;
    vm.runInContext(code,obj);
    return obj;
}
const clock=env(src.clock), control=env(src.tracking), counter=env(src.counter);
const report={rates:[],menu_cycles:[],tracking:[],ack:{}};
function profile(rate){
    const events=[];
    const p=env(src.profile,{profiles:JSON.parse(JSON.stringify(vm.runInNewContext(src.rows))),
        selectedProfileId:'raw_3920_2946_24',backendReady:true,busy:false,
        backendProfileId:'raw_3920_2946_24',intentSelected:(id)=>events.push(id)});
    Object.defineProperties(p,{
        selected:{get:()=>p.find(p.selectedProfileId)},
        selectionValid:{get:()=>p.selectedProfileId===p.selected.id},
        canRecord:{get:()=>vm.runInContext(src.canRecord,p)}
    });
    assert.deepEqual(Array.from(p.fpsList(p.selected.format),q=>q.fps),[24,25,30,50]);
    assert(p.selectFps(rate));
    assert.equal(p.canRecord,rate===24);
    p.backendProfileId=p.selectedProfileId;
    assert(p.canRecord);
    p.busy=true;
    assert(!p.selectFps(rate===50?24:50));
    assert(!p.canRecord);
    p.busy=false;
    assert(!p.selectFps(60));
    return p;
}
for(const rate of [24,25,30,50]){
    const p=profile(rate), id=p.selectedProfileId;
    const rec={session:'up',backendReady:true,profileId:id,phase:'idle'};
    const owner={rec,publishedSourcePid:33};
    owner.root=owner;
    assert(vm.runInNewContext('(function(){'+src.shared+'})()',owner));
    assert.equal(vm.runInNewContext(src.rawRate,owner),rate);
    assert.equal(clock.rateFor(id),rate);
    const ticket={id:'request',pid:33,seq:57,clip:'sample',sourceBase:8000,posted:6};
    for(const arm of src.paths){
        const raw={schema:1,codec:'prores_raw',state:'recording',token:arm.token,
            seq_ack:57,clip:'sample',guard:1,encoder_ready:1,error:0,
            submitted:3,harvested:3,written:2,bytes:900,uptime_ms:8300};
        const expected=arm.rate===rate?2:0;
        assert.equal(clock.validate(ticket,raw,ticket.id,33,id,6,0),expected);
        assert.equal(clock.clockCount(ticket,raw,rate,null),expected);
    }
    report.rates.push({rate,profile:id,sharedMl:true,matchedClock:true});
    testTracking(rate);
    testKeys(rate,p,rec);
}

function context() {
    return {enabled:true,video:true,context:'viewfinder',manual:false,focusMode:4,
        focusArea:2,objectDetection:0,backendReady:true,sourceValid:true,servicePid:33,
        sourceSeq:11,nativeSeedSeq:0,epoch:'vot/33/900/1',rawFrameCount:88,
        preferenceReady:true,afRunning:false,inSession:false,afCommandBusy:false,
        mlRunning:true,workerActive:true,sharedMl:true,touchTracking:false,
        arbitraryTracking:false,focusPoint:12,settingsOwned:false};
}
function testTracking(rate){
    const c=context(),tap={type:'tap',point:{x:.3,y:.4}};
    for(const bad of [{manual:true},{focusMode:8},{objectDetection:1},{objectDetection:2},
                       {focusArea:1},{context:'navigation'},{enabled:false}]){
        let result=control.step(control.initial(),tap,{...c,...bad},100);
        assert.equal(result.state.phase,'idle');
        assert.equal(result.effects.length,0);
    }
    let s=control.initial(), tick={type:'tick'},effects=[];
    function step(event,now){
        const result=control.step(s,event,c,now);
        s=result.state;
        effects.push(...result.effects.map(v=>v.type));
    }
    step(tap,100);
    assert.equal(s.phase,'claiming');
    assert.equal(s.mlShared,true);
    c.quietToken=s.token;
    step(tick,150);
    assert.equal(s.phase,'warm_arm');
    c.preferenceReady=false;
    step(tick,220);
    assert.equal(s.phase,'warm_arm');
    c.preferenceReady=true;
    step(tick,250);
    assert.equal(s.phase,'warming');
    c.rawFrameCount++;
    step(tick,300);
    assert.equal(s.phase,'seeding');
    assert(!effects.includes('start_af'));
    c.focusPoint=control.packedPoint(tap.point);
    c.touchTracking=c.arbitraryTracking=c.settingsOwned=true;
    step({type:'point_readback'},350);
    assert.equal(s.phase,'pending');
    c.inSession=c.afRunning=true;
    step({type:'receipt',receipt:{origin:'native_vot_result',epoch:c.epoch,
         nativeSeedSeq:1,frameSeq:12,observedAt:380,arbitrary:true,tracked:true,targetId:5,
         region:{x:.25,y:.35,width:.1,height:.1}}},400);
    assert.equal(s.phase,'locked');
    step({type:'cancel'},450);
    c.inSession=c.afRunning=false;
    step(tick,500);
    assert.equal(s.phase,'arming_clear');
    step(tick,550);
    c.touchTracking=c.arbitraryTracking=c.settingsOwned=false;
    c.focusPoint=12;
    step(tick,600);
    assert.equal(s.phase,'idle');
    assert(!effects.includes('stop_ml'));
    assert.equal(effects.filter(e=>e==='start_af').length,1);
    report.tracking.push({rate,lockedThenCleared:true,refusals:7,sharedGraphRetained:true});
}

function testKeys(rate,profiles,rec){
    let state='control_screen',count=45;
    const emitted=[], hardware=counter.create();
    counter.reset(hardware,33);
    const recorder={videoMode:true,stopNeedsRetry:false,get phase(){return rec.phase;},
        start:()=>gui.requestRecordingStart()};
    const keys=env(src.body,{
        recordingProfiles:profiles,hardwareShutterReady:true,viewfinderReady:false,
        galleryOpen:false,driveVisible:false,settingsOpen:false,idle:true,
        fullShutterDown:false,startCommandPending:false,recorder,
        commandDeadline:{restart:noop,stop:noop},stopRecording:()=>emitted.push('stop')});
    Object.defineProperty(keys,'canStart',{get:()=>vm.runInContext(src.canStart,keys)});
    keys.isFullPressEvent=e=>keys.isFullPressKey(e.key);
    const gui=env(src.main,{bodyKeys:keys,profileSelection:profiles,rec,recorder,guardWritable:true,
        shutterCounter:hardware,ShutterCounter:counter,shutterEpoch:33,shutterCounterReady:false,
        FileRequests:{read:(key,url,cb)=>cb(0,String(count))},videoShutterOverride:3,
        stockState:()=>state,menuHeld:false,menuDrain:false,menuGesture:0,nativeShutter:true,
        publishedSourcePid:33,modeTransition:{active:false},videoGallery:{visible:false},
        liveviewLoader:{item:{viewModel:{}}},videoMenuPending:false,afNavigationUntil:0,
        drive:{driveVisible:false},pendingRecordAfterExposure:null,isoWbShown:false,settingsOpen:false,
        shutterAwait:'',shutterQueuedEdges:0,shutterQueuePid:0,shutterQueueEpoch:0,
        shutterActionDeadline:0,shutterSequenceDispatch:false,votRecoveryHold:false,
        mainContentLoader:{item:{returnFromVideoMenu(){state='liveview';return true;}}},
        FocusProxy:{Gui:{popup_state:0}},HblmTypes:{E_GuiPopupState_None:0},
        uiLog:noop,logKey:noop,writeCmd:name=>emitted.push(name)});
    gui.pollShutter();
    assert.equal(gui.desiredAfContext(),'navigation');
    assert(gui.consumeVideoHalfPress({key:65},false));
    assert(gui.menuHeld && gui.menuDrain);
    assert.equal(state,'liveview');
    keys.viewfinderReady=true;
    assert.equal(gui.desiredAfContext(),'viewfinder');
    count++;
    gui.pollShutter();
    assert(gui.consumeVideoHalfPress({key:65},true));
    gui.pollShutter();
    assert(!gui.menuDrain && !gui.menuHeld);
    assert(gui.handleVideoFullPress({key:69},false));
    assert.deepEqual(emitted,[]);
    count++;
    gui.pollShutter();
    gui.pollShutter();
    assert.deepEqual(emitted,['start']);
    rec.phase='recording';
    keys.startCommandPending=false;
    gui.drainShutterEdges();
    count++;
    gui.pollShutter();
    assert.deepEqual(emitted,['start','stop']);
    report.menu_cycles.push({rate,emitted,halfPressReturned:true,menuCounterDrained:true});
}

for (const success of [false,true]) {
    const c=context();
    let slot='',count=0;
    const form=env(src.pref,{prefId:'',prefWritten:false,prefWriting:false,
        prefSerial:0,prefBody:'',preferenceFileBase:'local/',dispatch:noop,
        FileRequests:{write(key,url,value,cb){slot=value.split(' ')[0];count++;cb(0,'');return true;},
                      read(key,url,cb){cb(0,success?slot:'');return true;}}});
    let s=control.step(control.initial(),{type:'tap',point:{x:.3,y:.4}},c,0).state;
    c.quietToken=s.token;
    s=control.step(s,{type:'tick'},c,100).state;
    assert.equal(s.phase,'warm_arm');
    form.queuePreference('arm',true);
    for(let i=0;i<45;i++)form.pumpPreference();
    c.preferenceReady=form.prefId==='';
    assert.equal(c.preferenceReady,success);
    const result=control.step(s,{type:'tick'},c,3700);
    const blocked=result.effects.some(e=>e.type==='recovery_required');
    assert.equal(blocked,!success);
    if (blocked)assert.equal(control.quietReturn(null,c,3900),null);
    report.ack[success?'delivered':'lost']={blocked,count,preferenceReady:c.preferenceReady};
}
console.log(JSON.stringify(report));
