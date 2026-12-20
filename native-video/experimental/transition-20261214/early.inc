    // UI-only confirmation. Never changes rec.phase or routes a shutter edge.
    property string firstWanted:""
    property double firstStarted:0
    property var firstTicket:null
    property int firstOwner:0
    property int firstCount:0
    property string firstRate:""
    property int firstEpoch:0
    property bool firstPaint:false
    function endFirst(){
        ++firstEpoch
        firstWanted=""
        firstTicket=null
        firstCount=0
        firstOwner=0
    }
    function watchFirst(id) {
        if(!id || firstWanted===id || !rec.backendReady || !rec.fresh ||
           rec.usbHold || !recorder.rawRate || !root.publishedSourcePid || modeTransition.active)return
        endFirst()
        firstOwner=root.publishedSourcePid
        firstRate=rec.profileId
        firstStarted=Date.now()
        firstWanted=id
    }
    function canShowFirst(epoch){
        return epoch===firstEpoch && !!firstWanted && firstOwner===root.publishedSourcePid &&
             rec.profileId===firstRate && rec.backendReady && rec.fresh && !rec.usbHold &&
             rec.session==="up" && recorder.videoMode && !modeTransition.active &&
             ["idle","saved","starting","error"].indexOf(rec.phase)>=0 &&
             !videoGallery.visible && Date.now()>=firstStarted && Date.now()-firstStarted<2600
    }
    function readFirst() {
        var epoch=firstEpoch
        if(!canShowFirst(epoch)) { endFirst(); return }
        if(!firstTicket) {
            FileRequests.read("prr-ticket","file:///tmp/x2v-product/prr.ticket",function(status,text) {
                if(!canShowFirst(epoch) || (status!==0 && status!==200))return
                root.firstTicket=FirstReceipt.ticket(text,root.firstWanted,root.firstOwner)
            })
            return
        }
        FileRequests.read("prr-receipt","file:///tmp/x2v-live/status.json",function(status,text) {
            if(!canShowFirst(epoch) || (status!==0 && status!==200))return
            var v;try {v=JSON.parse(text)}catch(e){return}
            var n=FirstReceipt.validate(root.firstTicket,v,root.firstWanted,root.firstOwner,root.firstRate,rec.uptime)
            if(n>0 && !root.firstCount) {
                root.uiLog("first_raw_frame",{frames:n,request:root.firstWanted,seq:v.seq_ack})
                root.firstCount=n
            } else if(!n && root.firstCount && v && v.seq_ack>=root.firstTicket.seq) root.endFirst()
        })
    }
    Timer {
        interval:55;repeat:true;running:!!root.firstWanted
        onTriggered:root.readFirst()
    }
    Connections {
        target:root
        function onFrameSwapped(){
            if(!root.firstPaint)return
            root.firstPaint=false
            if(recordingOverlay.visible && recordingOverlay.recording)
                root.uiLog("first_red_swap",{frames:root.firstCount>0?root.firstCount:recorder.frames})
        }
    }
