    // Independent, bounded observations. Neither the connection nor its
    // counters depend on ShaderEffect.status or the old "presented" flag.
    property int windowSwaps: 0
    property int loadedSwaps: 0
    property int animTicks: 0
    property int loadedTicks: 0
    property double firstLoadedSwapMs: 0
    property double beganMs: Date.now()
    function witnesses() {
        var raw=[], queue=[targetWindow.contentItem], n=0;
        while (n<queue.length && n<600 && raw.length<6) {
            var o=queue[n++];
            if (!o || o===card || !o.visible) continue;
            if (typeof o.fragmentShader!=="undefined" && typeof o.useGainmap!=="undefined") {
                raw.push({name:String(o.objectName).slice(-36),status:o.status,
                          gain:o.useGainmap,lut:o.useLut,width:o.width,height:o.height,
                          shader:String(o.fragmentShader).split("/").pop()});
            }
            if (o.children) for (var i=0;i<o.children.length;i++) queue.push(o.children[i]);
        }
        return raw;
    }
    function observe(reason) {
        if (retired || !targetWindow || !owner || owner.token!==ticket) return;
        console.info("X2V_HDR_WITNESS",JSON.stringify({
            event:reason,t:Date.now(),epoch:ticket,serial:pair.serial,index:pair.frameIndex,
            status:effect.status,enums:[ShaderEffect.Compiled,ShaderEffect.Uncompiled,ShaderEffect.Error],
            stage:loaded,visible:visible,sameWindow:windowMatch,
            panel:targetWindow.visible,title:targetWindow.title,wh:[targetWindow.width,targetWindow.height],
            effectVisible:effect.visible,effectSize:[effect.width,effect.height],
            baseSize:[base.paintedWidth,base.paintedHeight],gainSize:[gain.paintedWidth,gain.paintedHeight],
            lutReady:!!table && table.hasRetainedContent && table.status===Image.Ready,
            shader:String(effect.fragmentShader),vertex:String(effect.vertexShader),
            info:String(effect.log||"").slice(0,175),weight:effect.weight,cap:effect.dispMaxCapLinear,
            swaps:windowSwaps,loadedSwaps:loadedSwaps,anim:animTicks,loadedAnim:loadedTicks,
            firstLoadedSwapMs:firstLoadedSwapMs,stock:witnesses()
        }));
    }
    Connections {
        target: card.targetWindow
        function onAfterAnimating() {
            if (card.retired) return;
            ++card.animTicks;
            if (card.loaded && card.visible) ++card.loadedTicks;
        }
        function onFrameSwapped() {
            if (card.retired) return;
            ++card.windowSwaps;
            if (card.loaded && card.visible && card.windowMatch) {
                ++card.loadedSwaps;
                if (card.loadedSwaps===1) {
                    card.firstLoadedSwapMs=Date.now()-card.beganMs;
                    Qt.callLater(card.observe,"first-swap");
                }
            }
        }
    }
    Timer {
        id: samples
        interval:200
        property int count:0
        running: !card.retired && count<9
        repeat:true
        onTriggered: {
            ++count;
            if (count===1 || count===4 || count===9) card.observe("sample-"+count);
        }
    }
