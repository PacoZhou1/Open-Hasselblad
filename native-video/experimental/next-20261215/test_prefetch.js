// Replay real waiting/page/ack spacing, and change one safety input per test.
const vm=require('node:vm'),fs=require('node:fs'),assert=require('node:assert/strict')
const dir=process.argv[2]
const sample=JSON.parse(fs.readFileSync(process.argv[3],'utf8')).events.filter(e=>e.e.startsWith('usb_'))
assert.deepEqual(sample.map(e=>e.d.cause||e.e),['waiting_view','pending','usb_auto_phocus'])
const wait=sample[1].t-sample[0].t,probe=sample[2].t-sample[1].t
const read=f=>fs.readFileSync(dir+'/'+f,'utf8')
const src=read('main.qml'),ix=src.indexOf('function checkPhocus(v)')
assert(ix>0)
const handler=src.slice(ix,src.indexOf('\n    }',ix)+6)
let trials=0
for(const rate of [24,25,30]){
  for(const test of ['ok','stale','newquestion','record','usb','store','off','timeout','noack',
     'chip','replybusy','hidden','disabled','wrongaction','nofresh','change','gallery','expire']){
    const v={schema:1,boot_pending:1,mode:'video',phase:'entering',photo_ready:true,source_pid:0,
      backend_ready:false,session:'down',usb_hold:true,usb_packet_fresh:true,usb_wait_reason:'none',
      usb_confirm:'0',job_kind:'',profile_id:'raw_3920_2946_'+rate}
    let ms=sample[0].t,page='',requests=[],acks=[]
    const c={usbError:{UID:0,ACTION:1},isUsbQuestion:true,usbLatch:{begin:0,done:false},earlyProbeAt:0,
        autoPhocus:test!=='disabled',autoPhocusRead:true,autoPhocusWriting:false,usbTicket:'',
        FocusProxy:{Storage:{},ErrorControl:{doAck:()=>acks.push(ms)}},Date:{now:()=>ms},
        pendingRecordAfterExposure:null,stockState:()=>page,modeTransition:{active:true,targetMode:'video'},
        bodyKeys:{startCommandPending:false},playbackController:{active:false},videoGallery:{visible:false},
        uiLog(){},usbTrace(){},FileRequests:{write:(_,p,x)=>{requests.push(x.trim());return true}},
        rec:{fresh:true,busy:true},UsbPolicy:{}}
    c.root=c
    vm.runInNewContext(read('UsbPolicy.js'),c.UsbPolicy)
    vm.runInNewContext(handler,c)
    if(test==='wrongaction')c.usbError.ACTION=3
    if(test==='nofresh')c.rec.fresh=false
    c.checkPhocus(v)
    assert.equal(requests.length,['disabled','wrongaction','nofresh'].includes(test)?0:1,test)
    ms+=probe
    v.usb_confirm=c.usbTicket
    c.checkPhocus(v)
    assert.equal(acks.length,0)
    ms=sample[1].t
    page=test==='hidden'?'':'usb_connected'
    switch(test) {
      case 'record':v.phase='recording';break
      case 'timeout':ms+=5000;break
      case 'noack':v.usb_confirm='0';break
      case 'off':c.autoPhocus=false;break
      case 'usb':v.usb_hold=false;break
      case 'chip':v.usb_packet_fresh=false;break
      case 'stale':v.usb_confirm='111';break
      case 'store':c.FocusProxy.Storage.export_storage_to_pc=true;break
      case 'change':v.job_kind='enter';break
      case 'gallery':c.videoGallery.visible=true;break
      case 'replybusy':v.usb_busy_id=c.usbTicket;break
      case 'expire':ms=sample[0].t+3000;break
      case 'newquestion':c.usbTicket='';c.earlyProbeAt=0;c.usbLatch={begin:0,done:false};c.usbError.UID++;break
    }
    c.checkPhocus(v);c.checkPhocus(v)
    assert.equal(acks.length,test==='ok'?1:0,test)
    if(test==='ok')assert.equal(acks[0],sample[1].t)
    trials++
  }
}
console.log(JSON.stringify({trials,wait,probe,mode:'Replay only. Assumes prompt and current matching storage receipt already available.'}))
