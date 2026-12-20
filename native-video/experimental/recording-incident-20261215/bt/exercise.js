const fs=require("fs"),vm=require("vm"),assert=require("node:assert/strict")
const dir=process.argv[2],delay=Number(process.argv[3])
const read=name=>fs.readFileSync(dir+"/"+name,"utf8")
const main=read("main.qml"),stock=read("X2VMainContent.qml")
function fn(s,name){
    const start=s.indexOf("function "+name+"(")
    assert(start>0)
    let depth=1,end=s.indexOf("{",start)+1
    while(depth && end<s.length){let k=s[end++];depth+=(k==="{")-(k==="}")}
    assert.equal(depth,0);return s.slice(start,end)
}
const probe=main.slice(main.indexOf("    property var pendingBtReturn:"),main.indexOf("    property string lastStockState:"))
const timer="function attempt(){"+probe.split("onTriggered: {")[1].split("\n        }")[0]+"\n}"
let total=0,allowed=0
function fixture(fps,phase="idle"){
    let restored=0
    const h={E_SystemState_Active:1,E_GuiPopupState_None:0}
    const c=vm.createContext({t:5000,Page:'liveview',pendingBtReturn:null,
       HblmTypes:h,FocusProxy:{System:{system_state:1},Gui:{popup_state:0}},
       modeTransition:{active:false},root:null,publishedSourcePid:301,cmdCount:1,menuGesture:4,
       videoGallery:{visible:false},drive:{driveVisible:false},pendingRecordAfterExposure:null,
       videoMenuPending:false,settingsOpen:false,isoWbShown:false,menuHeld:false,
       guardWritable:true,inputRoute:3,videoShutterOverride:3,bodyKeys:{hardwareShutterReady:true,idle:true,startCommandPending:false},
       rec:{phase,mode:'video',profileId:'raw_3920_2946_'+fps,session:'up',usbHold:false,busy:false,backendReady:true},
       recorder:{videoMode:true,stopNeedsRetry:false},profileSelection:{canRecord:true},
       mainContentLoader:{},uiLog(){}})
    c.root=c;c.stockState=()=>c.Page;c.Date={now:()=>c.t}
    const act=vm.createContext({root:{state:"control_screen",videoHandoffControlled:false},HblmTypes:h,
        mainViewModel:{setLiveView(v){assert.equal(v,true);restored++},mainMenu:{},controlScreen:{}},
        control_drawer_loader:{item:{activeFocus:true,state:"control_screen"},visible:true},
        stateMachineViewModel:{allowTransparentState:true,systemState:1},swipe_area:{},timeout_text_loader:{}})
    vm.runInContext(fn(stock,"returnFromVideoMenu"),act)
    c.mainContentLoader.item=act
    c.BtReturn=vm.createContext({})
    vm.runInContext(read("BtReturn.js"),c.BtReturn)
    vm.runInContext([fn(main,"btReturnSnapshot"),fn(main,"observeBtPage"),timer].join("\n"),c)
    return {c,act,go(page,dt=1){c.t+=dt;c.observeBtPage(c.Page,page);c.Page=page},
        tick(ms){c.t+=ms;c.attempt()},
        check(expected){
            assert.equal(restored,expected);c.attempt();assert.equal(restored,expected)
            total++;allowed+=expected
        }}
}
for (const f of [24,25,30]) {
    for(const phase of ['idle','saved']){
       let v=fixture(f,phase)
       v.go("bt_connection_request")
       v.c.bodyKeys.hardwareShutterReady=false
       v.go("control_screen",delay);v.tick(500)
       assert(v.c.pendingBtReturn!==null)
       v.c.bodyKeys.hardwareShutterReady=true;v.tick(540);v.check(1)
    }
    for(const change of [
      x=>x.c.cmdCount++,x=>x.c.menuGesture++,x=>x.c.publishedSourcePid++,
      x=>x.c.rec.profileId="raw_3920_2946_"+(f===30?25:30),x=>x.c.rec.phase="starting",
      x=>x.c.rec.phase="recording",x=>x.c.rec.phase="finalizing",x=>x.c.rec.phase="error",
      x=>x.c.rec.mode="photo",x=>x.c.rec.session="down",x=>x.c.rec.usbHold=true,
      x=>x.c.videoGallery.visible=true,x=>x.c.drive.driveVisible=true,x=>x.c.shutterQueuedEdges=1,
      x=>x.c.bodyKeys.startCommandPending=true,x=>x.c.modeTransition.active=true,
      x=>x.c.FocusProxy.System.system_state=2,x=>x.c.inputRoute=0,
      x=>x.act.control_drawer_loader.item.activeFocus=false,x=>x.act.stateMachineViewModel.activeError=true,
      x=>x.act.mainViewModel.controlScreen.popupActive=true,x=>x.c.t+=65000,
      x=>x.c.t-=80000,x=>x.go('main_menu'),x=>x.go('usb_connected')]){
        const v=fixture(f)
        v.go('bt_connection_request');change(v);v.go('control_screen',delay);v.tick(120);v.tick(2350);v.check(0)
    }
    for (const before of ['control_screen','main_menu','error']){
        const v=fixture(f)
        v.go(before);v.go('bt_connection_request');v.go('control_screen',delay);v.tick(100);v.check(0)
    }
}
console.log(JSON.stringify({attempts:total,oneLiveViewRequest:allowed,noAction:total-allowed}))
