    property bool motionEnabled:false
    property int motionSeen:0
    property string motionNext:""
    property var motionXhr:null
    function motionReceipt(body) {
        motionNext=body;
        if(motionXhr)return;
        var req=new XMLHttpRequest();
        motionXhr=req;motionNext="";
        req.onreadystatechange=function() {
            if(req.readyState!==4 || root.motionXhr!==req)return;
            req.onreadystatechange=null;root.motionXhr=null;
            if(root.motionNext)root.motionReceipt(root.motionNext);
        };
        try {
            req.open("PUT","file:///tmp/x2v-prr-motion/ack");
            req.send(body);
        } catch(e) { req.onreadystatechange=null;motionXhr=null; }
    }
    function motionWatermark() {
        if(!motionSeen)return;
        var keep=[];
        for(var s in hdrOwned)if(hdrOwned[s]==="motion")keep.push(Number(s));
        if(keep.length>3)return;
        while(keep.length<3)keep.push(0);
        motionReceipt("M1 "+motionSeen+" "+keep.join(" ")+"\n");
    }
    function acceptMotionSerial(text) {
        var r=text.split("\n");
        if((r.length!==3 && r.length!==4) || r[1]!==activeSource || !activeSource ||
           closing || posting || lastPhase!=="playing" || session.phase!=="playing")return;
        var n=Number(r[0]);
        if(!Number.isSafeInteger(n) || n<=0 || n>2147483647)return;
        drawLocal(n);
        if(r.length!==4 || !motionEnabled)return;
        var m=/^M([01]) ([0-9]{1,10}) ([0-9]{1,10})$/.exec(r[2]);
        if(!m)return;
        var s=Number(m[2]),i=Number(m[3]);
        if(!s || s>2147483647 || i>2147483647 || s<=motionSeen)return;
        var missed=s>motionSeen+1;
        motionSeen=s;
        if(m[1]!=="1" || n!==lastGeneration || s<=hdrSeen){motionWatermark();return;}
        hdrSeen=s;hdrOffered=s;hdrOwned[s]="motion";
        hdrPair({schema:1,motion:true,phase:"playing",source:activeSource,serial:s,
            sessionId:activeSession,requestId:activeRequest,operationEpoch:operationEpoch,
            frameIndex:i,generation:n,width:486,height:364,base:"base-"+s+".ppm",
            gain:"gain-"+s+".ppm",sdr:"",sdrVia:"B5",hdrReady:true,
            basePrimaries:"P3-D65",baseGamma:2.2,gainmapGamma:1,
            minimumGainmapValue:0,maximumGainmapValue:4,epsilonBase:0,
            epsilonTarget:0,capacityMin:0,capacityMax:4});
        if(missed)motionWatermark();
    }
    onMotionEnabledChanged: if (!motionEnabled && activeSource && activeSession>=0) {
        if(hdrOffered || hdrReading) revokeHdr();
        try { sendCmd("motion-off\n",null); } catch(e) {}
    }
