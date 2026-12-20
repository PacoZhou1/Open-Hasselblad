// Replay the package's actual USB and transition functions with mocked I/O.
const vm=require("node:vm"),fs=require("fs"),assert=require("node:assert/strict")
const path=process.argv[2], read=x=>fs.readFileSync(path+'/'+x,'utf8')
const src=read('main.qml'), a=src.indexOf('function checkPhocus(v)'), f=src.slice(a,src.indexOf('\n    }',a)+6)
let trials=0
for(const rate of [24,25,30]){
    const base={schema:1,boot_pending:1,mode:'video',phase:'entering',photo_ready:true,source_pid:0,backend_ready:false,session:'down',
      usb_hold:true,usb_packet_fresh:true,usb_wait_reason:'none',job_kind:'',profile_id:'raw_3920_2946_'+rate}
    for(const bad of [{},{autoPhocus:false},{isUsbQuestion:false},{phase:'recording'},{source_pid:43},{usb_hold:false},
        {job_kind:'enter'},{usb_packet_fresh:false},{usb_wait_reason:'connected'},{export_storage_to_pc:true},
        {ptp_mode_enabled:true},{storage_processing_counter:1},{format_active:true},{remove_active:true},{boot_pending:0},
        {phase:'finalizing'},{photo_ready:false},{backend_ready:true},{wrong_ticket:true},{pendingRecordAfterExposure:true}]) {
        let ack=0
        let c={usbError:{UID:0,ACTION:1},isUsbQuestion:true,usbLatch:{begin:0,done:false},autoPhocus:true,autoPhocusRead:true,
          autoPhocusWriting:false,usbTicket:'',FocusProxy:{Storage:bad,ErrorControl:{doAck:()=>++ack}},
          pendingRecordAfterExposure:null,stockState:()=>'usb_connected',modeTransition:{active:true,targetMode:'video'},
          bodyKeys:{startCommandPending:false},playbackController:{active:false},videoGallery:{visible:false},uiLog(){},usbTrace(){},
          FileRequests:{write:()=>true},rec:{fresh:true,busy:true},UsbPolicy:{},...bad}
        c.root=c
        vm.runInNewContext(read('UsbPolicy.js'),c.UsbPolicy)
        vm.runInNewContext(f,c)
        const v={...base,...bad}
        c.checkPhocus(v);assert.equal(ack,0)
        v.usb_confirm=bad.wrong_ticket?'wrong':c.usbTicket
        c.checkPhocus(v);c.checkPhocus(v)
        assert.equal(ack,Object.keys(bad).length?0:1,JSON.stringify(bad))
        trials++
    }
}
console.log("PASS",trials,"boot USB cases")
