    // A serial is published only after the matching PPM has been renamed.
    // Commands and the timeline stay on the normal acknowledged channel.
    property bool localFrames:false
    function drawLocal(n) {
        if (!Number.isInteger(n) || n<=0 || n<=lastGeneration) return;
        lastGeneration=n;
        frameUrl="file://"+root.frameFile.replace(/frame[.]ppm$/, "bank"+(n%4)+".ppm")+"?"+n;
    }
    Timer {
        running:root.localFrames && root.lastPhase==="playing" && !root.posting &&
                !root.closing && root.activeSource.length>0 && root.lastGeneration>0
        repeat:true
        interval:16
        onTriggered:{
            var epoch=root.operationEpoch,token=root.activeSession,command=root.activeRequest;
            FileRequests.read("prr-player-generation","file://"+root.frameFile.replace(/frame[.]ppm$/, "serial"),function(status,text){
                if(epoch!==root.operationEpoch||root.closing||root.posting||!root.localFrames||
                   root.lastPhase!=="playing"||token!==root.activeSession||command!==root.activeRequest)return;
                var rows=text.split("\n");
                if(rows.length!==3||rows[1]!==root.activeSource)return;
                root.drawLocal(Number(rows[0]));
            });
        }
    }
