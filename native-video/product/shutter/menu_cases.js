// Exercise the extracted release methods with separate Window and MainContent scopes.
const assert = require("node:assert/strict"), vm = require("node:vm");
module.exports = function(c, source, calls) {
  let returns = 0;
  const types = {E_SystemState_Active:1, E_GuiPopupState_None:0};
  const d = {activeFocus:true, state:""};
  const sm = {systemState:1,allowTransparentState:true};
  const menu = {}, control = {};
  const q = vm.createContext({state:"main_menu", control_drawer_loader:{item:d,visible:true},
    stateMachineViewModel:sm,mainViewModel:{mainMenu:menu,controlScreen:control,
      setLiveView(on){assert.equal(on,true);returns++}},
    swipe_area:{}, timeout_text_loader:{}, HblmTypes:types});
  q.root=q;
  c.stockState=()=>q.state;
  vm.runInContext(source,q);
  c.FocusProxy.Gui={popup_state:0};
  Object.assign(c,{hardwareShutterReady:true, idle:true, profileSelection:{canRecord:true},
    videoGallery:{visible:false},drive:{driveVisible:false},mainContentLoader:{item:q},
    HblmTypes:types,experimentalUiLoader:{item:{menuReturnAllowed:true}}});
  const press = repeat => {
    const event = {key:65,isAutoRepeat:!!repeat};
    c.keyPressed(event); assert.ok(event.accepted);
    c.keyReleased(event);
  };
  press(); press(true); assert.equal(returns,1);
  q.state="control_screen"; d.state="control_screen"; press(); assert.equal(returns,2);
  q.state="main_menu"; d.state=""; c.settingsOpen=true; press(); assert.equal(returns,3);
  c.experimentalUiLoader.item.menuReturnAllowed=false; press(); c.settingsOpen=false;
  for(const [obj,k,val] of [
    [q,"state","usb_connected"],[q,"state","exposing"],[q,"state","error"],
    [q,"state","liveview"], [q,"videoHandoffControlled",true],
    [d,"state","main_menu"], [d,"activeFocus",false], [sm,"systemState",2],
    [menu,"keepStateOnExit",true],[menu,"factoryResetActive",true],
    [sm,"activeError",true],[sm,"blockKeys",true],[sm,"exposing",true],
    [control,"popupActive",true],[q.swipe_area,"animatingSwipe",true],
    [c,"guardWritable",false],[c,"hardwareShutterReady",false],
    [c.modeTransition,"active",true],[c,"startCommandPending",true],
    [c,"shutterAwait","start"],[c,"shutterQueuedEdges",1],
    [c.rec,"phase","starting"], [c.rec,"phase","recording"],
    [c.rec,"phase","finalizing"], [c.rec,"phase","error"],
    [c.profileSelection,"canRecord",false],[c.drive,"driveVisible",true],
    [c.videoGallery,"visible",true],[c,"pendingRecordAfterExposure",{}],
    [c.FocusProxy.Gui,"popup_state",1],[c.rec,"backendReady",false]]) {
    const old=obj[k]; obj[k]=val; press(); obj[k]=old;
    assert.equal(returns,3,k);
  }
  const counter = n => { c.pollShutter(); calls.shift()(0,String(n)); };
  counter(5);
  for(const order of ["held","delayed"]) {
    q.state="main_menu";
    c.keyPressed({key:65});
    q.state="liveview";
    if(order==="held") counter(6);
    c.pollShutter();
    c.keyReleased({key:65});
    calls.shift()(0,"6"); // old read completes after release
    counter(""); // transient empty file
    assert.ok(c.menuDrain);
    counter(order==="held"?6:7);
    assert.ok(!c.menuDrain);
  }
  q.state="main_menu";
  c.keyPressed({key:65}); q.state="liveview";
  counter(8);
  assert.ok(c.menuHeld);
  c.keyPressed({key:65}); // missing release when menu lost focus
  assert.ok(!c.menuHeld && !c.menuDrain);
  c.keyReleased({key:65});
  c.resetShutterCounter();
};
