const fs = require("fs"), vm = require("vm"), assert = require("node:assert/strict");
const read = name => fs.readFileSync(process.argv[2]+"/"+name,"utf8");
const main=read("main.qml"), body=read("BodyKeys.qml"), stock=read("X2VMainContent.qml");
const menuVersion = main.includes("function videoMenuHalf(");
function fn(src,name) {
  const start=src.indexOf("function "+name+"(");
  assert.ok(start>=0,name);
  let end=src.indexOf("{",start)+1,depth=1;
  while(depth && end<src.length) { const c=src[end++]; depth+=(c==="{")-(c==="}"); }
  return src.slice(start,end).replace(": KeyEvent","");
}
for (const fps of [24,25,30]) {
  const c=vm.createContext({rec:{session:"up",backendReady:true,phase:"idle",profileId:"raw_3920_2946_"+fps},
      recorder:{videoMode:true,stopNeedsRetry:false,phase:"idle"}, publishedSourcePid:429, shutterEpoch:3,
      videoShutterOverride:3,inputRoute:2,guardWritable:true,nativeShutter:true, shutterCounterReady:false,
      modeTransition:{active:false}, FocusProxy:{Camera:{}}, stockState:()=>"liveview", uiLog(){}, logKey(){},
      semanticShutterInput(){}, shutterQueuedEdges:0,shutterAwait:"",shutterQueuePid:0,shutterQueueEpoch:0,
      startCommandPending:false,pendingRecordAfterExposure:null,stopRecording(){stops++}, startRecording(){starts++;return true},
      canStart:true, FileRequests:{read(k,u,cb){calls.push(cb)}}, cancelPendingExposureRecord(){},
      KeyFn:undefined,stateMachineViewModel:{keyPressed(){photos++}}, console:{info(){}},swipe_area:{animatingSwipe:true}});
  let calls=[], starts=0,stops=0,photos=0;
  c.root=c;c.bodyKeys=c;
  vm.runInContext("var ShutterCounter=(function(){"+read("ShutterCounter.js").replace(".pragma library","")+
      "\nreturn {observe,create,reset}})();var shutterCounter=ShutterCounter.create();ShutterCounter.reset(shutterCounter,429)",c);
  for (const [source,names] of [[main,"ensureVideoKeys consumeVideoKey consumeVideoHalfPress handleVideoFullPress pollShutter queueShutterEdges drainShutterEdges cancelShutterSequence shutterTrigger resetShutterCounter"],
       [body,"isHalfPressEvent isFnEvent isFullPressKey isFullPressEvent recordToggle"],[stock,"keyPressed keyReleased"]])
      for (const name of names.split(" ")) vm.runInContext(fn(source,name),c);
  c.videoKeyHandler=c.consumeVideoKey;
  if(menuVersion) {
    Object.assign(c,{menuGesture:0,menuHeld:false,menuDrain:false});
    for(const f of ["videoMenuHalf","releaseMenuHalf","skipMenuCounter"])
      vm.runInContext(fn(main,f),c);
    require("./shutter/menu_cases")(c,fn(stock,"returnFromVideoMenu"),calls);
  }
  c.ensureVideoKeys();assert.equal(c.FocusProxy.Camera.forward_input_events,3);
  const edge=n=>{c.pollShutter();calls.shift()(0,String(n));};
  edge(10); // initial counter is a baseline
  for(const key of [65,69]) for(const repeat of [false,true]) {
      const event={key,isAutoRepeat:repeat,accepted:false}; c.keyPressed(event); assert.ok(event.accepted);
      c.keyReleased(event);
  }
  assert.deepEqual([photos,starts,stops],[0,0,0]);
  edge(11); edge(11); assert.equal(starts,1);
  c.rec.phase=c.recorder.phase="recording"; c.canStart=false;
  edge(12); assert.equal(stops,1);
  c.pollShutter(); c.publishedSourcePid=431;c.resetShutterCounter();calls.shift()(0,"13");
  assert.equal(c.shutterCounterReady,false);
  c.guardWritable=false;c.FocusProxy.Camera.forward_input_events=0;c.ensureVideoKeys();
  assert.equal(c.FocusProxy.Camera.forward_input_events,0);
  c.videoShutterOverride=0;c.recorder.videoMode=false;c.keyPressed({key:69});assert.equal(photos,1);
}
console.log("PASS: half/full, hold, repeated count, start/stop, late reply, photo return (shared 24/25/30 path)" +
    (menuVersion ? "; menu navigation + modal guards" : ""));
