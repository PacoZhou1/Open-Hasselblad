    signal hdrPair(var snapshot)
    property int hdrSeen: 0
    property int hdrOffered: 0
    property int hdrReading: 0
    property var hdrRequest: null
    property var hdrOwned: ({})
    function releaseHdr(serial) {
        if (!Number.isSafeInteger(serial) || serial<=0 || serial>2147483647) return;
        delete hdrOwned[serial];
        if (hdrOffered===serial) hdrOffered=0;
        try { sendCmd("hdr-release "+serial+"\n",null); } catch(e) {}
    }
    function revokeHdr() {
        var old=hdrRequest, n=hdrReading;
        hdrRequest=null;hdrReading=0;hdrOffered=0;
        hdrDeadline.stop();
        if (old) {
            old.onreadystatechange=null;
            try { old.abort(); } catch(e) {}
        }
        if(n)releaseHdr(n);
        hdrPair(null);
    }
    Timer {id:hdrDeadline;interval:1500;repeat:false;onTriggered:root.revokeHdr()}
    function checkHdrChange(st) {
        if (!(hdrOffered || hdrReading)) return;
        if(st.source!==activeSource || st.phase!==lastPhase ||
           st.generation!==lastGeneration || st.hdrSerial!==(hdrOffered || hdrReading))revokeHdr();
    }
    function acceptHdr(st) {
        var serial=st.hdrSerial;
        if (!Number.isSafeInteger(serial) || serial<=hdrSeen || serial>2147483647) return;
        hdrSeen=serial;
        var sid=activeSession, rid=activeRequest, epoch=operationEpoch, src=activeSource;
        function current() {
            return !root.closing && !root.posting && root.operationEpoch===epoch &&
              root.activeSession===sid && root.activeRequest===rid &&
              root.activeSource===src && src && st.source===src &&
              st.generation===root.lastGeneration && Number.isSafeInteger(st.index) &&
              st.index>=0 && (st.phase==="paused" || st.phase==="ended") &&
              root.lastPhase===st.phase && root.session.phase===st.phase;
        }
        if(!current()){releaseHdr(serial);return;}
        var xhr=new XMLHttpRequest();
        hdrReading=serial;hdrRequest=xhr;
        xhr.onreadystatechange=function(){
            if(xhr.readyState!==4 || root.hdrRequest!==xhr)return;
            xhr.onreadystatechange=null;
            root.hdrRequest=null;root.hdrReading=0;hdrDeadline.stop();
            var v=null;
            if(current() && (xhr.status===0 || xhr.status===200) && xhr.responseText.length<=1024){
                try { v=JSON.parse(xhr.responseText); } catch(e) {}
            }
            if(!v || v.schema!==1 || v.hdrReady!==true || v.serial!==serial ||
               v.source!==src || v.generation!==st.generation || v.frameIndex!==st.index ||
               v.width!==972 || v.height!==728 || v.basePrimaries!=="P3-D65" ||
               v.baseGamma!==2.2 || v.gainmapGamma!==1 || v.minimumGainmapValue!==0 ||
               v.maximumGainmapValue!==4 || v.epsilonBase!==0 || v.epsilonTarget!==0 ||
               v.capacityMin!==0 || v.capacityMax!==4 || v.base!=="base-"+serial+".ppm" ||
               v.gain!=="gain-"+serial+".ppm" || v.sdr!=="sdr-"+serial+".ppm"){
                root.releaseHdr(serial);return;
            }
            v.sessionId=sid;v.requestId=rid;v.operationEpoch=epoch;v.phase=st.phase;
            root.hdrOffered=serial;root.hdrOwned[serial]=true;
            root.hdrPair(v);
        };
        try {
            xhr.open("GET","file:///tmp/x2v-prr-hdr/ready-"+serial+".json");
            hdrDeadline.restart();xhr.send();
        } catch(e) { revokeHdr(); }
    }
