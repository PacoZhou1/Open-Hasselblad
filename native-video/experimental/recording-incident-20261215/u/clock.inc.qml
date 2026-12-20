    // Direct read of the current receiver's written-frame count. The
    // supervisor retains sole authority over the shutter and recording.
    property int clockEpoch: 0
    property string clockRequest: ""
    property int clockOwner: 0
    property string clockProfile: ""
    property var clockTicket: null
    property var clockProof: null
    property double clockTick: 0
    property bool clockPending: false
    readonly property bool displayProof: !!clockRequest && rec.phase==="recording" &&
        rec.mode==="video" && rec.session==="up" && !rec.usbHold && !modeTransition.active &&
        rec.profileId===clockProfile && FirstReceipt.displayable(clockProof,clockTick,rec.seenAt)
    function stopDisplayClock(){
        ++clockEpoch
        clockRequest=""
        clockOwner=0
        clockWritten=0
        clockTicket=null
        clockPending=false
        clockProof=null
    }
    function followDisplay(v) {
        if(v.mode!=="video" || v.session!=="up" || v.usb_hold!==false ||
            v.backend_ready!==true || v.fresh!==true || v.codec!=="prores_raw" ||
            v.phase!=="recording" || !Number.isInteger(v.source_pid) || v.source_pid<2 ||
            !FirstReceipt.rateFor(v.profile_id) || !v.command_id || modeTransition.active) {
            if(clockRequest) stopDisplayClock()
            return
        }
        if(clockRequest===v.command_id && clockOwner===v.source_pid && clockProfile===v.profile_id) return
        stopDisplayClock()
        if(!rec.fresh) return
        clockOwner=v.source_pid
        clockProfile=v.profile_id
        clockTick=Date.now()
        clockRequest=v.command_id
    }
    function pollDisplay(){
        clockTick=Date.now()
        if(!clockRequest || clockPending || rec.phase!=="recording") return
        var epoch=clockEpoch
        clockPending=true
        if(!clockTicket) {
            FileRequests.read("clock-ticket","file:///tmp/x2v-product/prr.ticket",function(status,text){
                if(epoch!==clockEpoch) return
                root.clockPending=false
                if(status===0 || status===200)
                    root.clockTicket=FirstReceipt.ticket(text,root.clockRequest,root.clockOwner)
            })
            return
        }
        FileRequests.read("clock-progress","file:///tmp/x2v-live/status.json",function(status,text){
            if(epoch!==clockEpoch)return
            root.clockPending=false
            if(status!==0 && status!==200)return
            var v;try { v=JSON.parse(text) } catch(e){return}
            var now=Date.now()
            var proof=FirstReceipt.updateProof(root.clockTicket,recorder.rawRate,root.clockProof,v,now)
            root.clockTick=now
            root.clockProof=proof
            if(proof && proof.live && proof.written>root.clockWritten)
                root.clockWritten=proof.written
        })
    }
    property int clockWritten: 0
    Timer {
        interval:200;repeat:true;running:!!root.clockRequest
        onTriggered:root.pollDisplay()
    }
