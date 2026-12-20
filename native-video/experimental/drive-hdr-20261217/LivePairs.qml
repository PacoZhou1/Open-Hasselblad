import QtQuick

// Test-only adapter for same-frame P3 + gain. No camera, exposure or ISP commands.
Item {
    id: root
    objectName: "x2vLivePairs"
    visible: false
    property bool permitted: false
    property int sourcePid: 0
    property string directory: "file:///tmp/x2v-live/monitor/"
    property double lifetime: 0
    property double lease: 0
    property int pid: 0
    property int activeSession: 0
    property int activeRequest: 0
    property int operationEpoch: 0
    property int lastGeneration: 0
    property string activeSource: ""
    property bool closing: true
    readonly property bool posting: false
    readonly property string lastPhase: activeSource ? "playing" : "idle"
    readonly property var session: ({pendingOp:"",active:!!activeSource})
    readonly property bool streaming: !!activeSource && !closing && permitted && pid===sourcePid
    property double lastNative: 0
    property double lastSource: 0
    property double acked: 0
    property double discarded: 0
    property var held: ({})
    property int received: 0
    property int tooLate: 0
    property int rejected: 0
    property int skipped: 0
    property string reason: ""
    property bool draining: false
    property double started: 0
    property double lastGood: 0
    property double lastClock: 0
    property int clockSkew: 0
    signal hdrPair(var snapshot)
    signal staticProof(var st)
    signal withdrawn(string why)

    // Reuse one asynchronous request per channel. A late response never
    // inherits the lease of an intervening session, including on pid reuse.
    property var lanes: ({})
    function io(key,method,data,done) {
        var r=lanes[key];
        if (!r) {
            r={xhr:new XMLHttpRequest(),busy:false,complete:null};
            lanes[key]=r;
            r.xhr.onreadystatechange=function(){
                if (r.xhr.readyState!==4) return;
                var f=r.complete;
                var ok=r.xhr.status===0 || r.xhr.status===200;
                var body=r.xhr.responseText;
                r.busy=false; r.complete=null;
                if(f) f(ok,body);
            }
        }
        if (r.busy) return false;
        r.complete=done; r.busy=true;
        try {
            r.xhr.open(method,directory+key);
            if (method==="GET") r.xhr.send();
            else r.xhr.send(data);
        } catch(e) {
            r.busy=false; r.complete=null;
            return false;
        }
        return true;
    }
    function request() {
        if (!streaming) return;
        var now=Date.now();
        if (now<lastClock || now-lastClock>970) { close("monitor-clock");return; }
        lastClock=now;
        io("request","PUT","L1 "+pid+" "+lease+" "+now+"\n",null);
    }
    function begin() {
        if (!permitted || !sourcePid || !closing || draining || Object.keys(held).length ||
            (lanes.request && lanes.request.busy) || (lanes.ack && lanes.ack.busy)) return false;
        lease=Math.max(lease+1,Date.now());
        pid=sourcePid;
        lastNative=lastSource=acked=discarded=0;
        received=tooLate=rejected=skipped=0;
        reason="";
        ++activeSession; ++activeRequest; ++operationEpoch;
        started=lastClock=Date.now(); lastGood=0;
        closing=false;
        activeSource="monitor-"+pid+"-"+lease;
        request();
        return true;
    }
    function close(why) {
        if (closing) return;
        closing=true;
        ++operationEpoch;
        reason=why;
        activeSource="";
        draining=true;
        withdrawn(why);
        Qt.callLater(cleanup);
    }
    function cleanup() {
        if (!draining || (lanes.request && lanes.request.busy)) return;
        if (!cleared) {
            if (io("request","PUT","0\n",null)) cleared=true;
            return;
        }
        flush();
        if (!Object.keys(held).length && !(lanes.ack && lanes.ack.busy)) {
            draining=false;cleared=false;
        }
    }
    property bool cleared:false
    function releaseHdr(id) {
        if (!Object.prototype.hasOwnProperty.call(held,id)) return;
        delete held[id];
        flush();
    }
    function flush() {
        var to=lastNative;
        for (var key in held) to=Math.min(to,held[key].n-1);
        if (!lease) return;
        if (discarded<=to) discarded=0;
        var token=lease;
        if (to<=acked) {
            // A displayed image can pin the cumulative watermark. If both
            // other slots aged out, only the packet we rejected can be reused.
            var drop=discarded;
            if (drop>0)
                io("ack","PUT","D1 "+pid+" "+lease+" "+drop+".\n",function(ok){
                    if (token===root.lease && ok && drop===root.discarded) root.discarded=0;
                });
            return;
        }
        io("ack","PUT","L1 "+pid+" "+lease+" "+to+"\n",function(ok){
            if (token===root.lease && ok) root.acked=Math.max(root.acked,to);
        });
    }
    function accept(body) {
        if (!streaming || !body || body.length>160) return;
        var t=/^L1 ([1-9][0-9]*) ([1-9][0-9]*) ([1-9][0-9]*) ([012]) ([1-9][0-9]*) ([1-9][0-9]*) ([1-9][0-9]*)\n?$/.exec(body);
        if (!t || Number(t[1])!==pid || Number(t[2])!==lease) { ++rejected;return; }
        for (var i=1;i<8;++i) if (!Number.isSafeInteger(Number(t[i]))) { ++rejected;return; }
        var n=+t[3], slot=+t[4], frame=+t[5], us=+t[6], ts=+t[7];
        if (n<=lastNative) return;
        for (var k in held) if (held[k].slot===slot) { close("slot-reused");return; }
        if (lastNative>0) skipped+=n-lastNative-1;
        lastNative=n;
        if (us<=lastSource || frame>4294967295) { close("bad-source-order");return; }
        var now=Date.now();
        if (ts<started || now<ts || now-ts>100) { ++tooLate; discarded=n; flush();return; }
        lastGood=now;
        lastSource=us;
        var unique=++lastGeneration;
        held[unique]={n:n,slot:slot};
        ++received;
        hdrPair({schema:1,motion:true,live:true,slot:slot,stampMs:ts,phase:"playing",
            source:activeSource,serial:unique,sessionId:activeSession,requestId:activeRequest,
            operationEpoch:operationEpoch,frameIndex:frame,generation:unique,
            width:486,height:364,base:"base"+slot+".ppm",gain:"gain"+slot+".ppm",
            sdr:"",sdrVia:"ISP",hdrReady:true,basePrimaries:"P3-D65",baseGamma:2.2,gainmapGamma:1,
            minimumGainmapValue:0,maximumGainmapValue:4,epsilonBase:0,epsilonTarget:0,
            capacityMin:0,capacityMax:4});
        flush();
    }
    function poll() {
        if (!streaming) return;
        var now=Date.now();
        if ((lastGood && now-lastGood>1300) || (!lastGood && now-started>1800)) {
            close(lastGood?"monitor-stalled":"monitor-not-ready");return;
        }
        var token=lease;
        flush();
        io("serial","GET","",function(ok,data) {
            if (ok && token===root.lease && root.streaming) root.accept(data);
        });
    }
    onPermittedChanged: if (!permitted && !closing) close("withdrawn")
    onSourcePidChanged: if (pid!==sourcePid && !closing) close("source-changed")
    Timer { interval:300; running:root.streaming; repeat:true; onTriggered:root.request() }
    Timer { interval:30; running:root.streaming; repeat:true; onTriggered:root.poll() }
    Timer { interval:50; running:root.draining; repeat:true; onTriggered:root.cleanup() }
}
