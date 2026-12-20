                    property bool parked:false
                    property bool catchingUp:false
                    readonly property bool canPark: !!videoHdr && videoHdr.showing &&
                        !!rgbSurface.activeSource && rgbSurface.lastPhase==="playing" &&
                        !rgbSurface.closing && !rgbSurface.posting &&
                        playbackController.ready && !playbackController.pendingOp
                    onCanParkChanged: if (!canPark && parked) wake()
                    onWantChanged: {
                        if (!want) parked=false;
                        if (!canPark && parked) wake();
                        else if (parked) ++root.sdrSkips;
                        else next();
                    }
                    onParkedChanged: {
                        root.sdrParked=parked;
                        if (parked) ++root.sdrParks;
                    }
                    function wake() {
                        if (!parked) return;
                        parked=false;
                        if (!want || !rgbSurface.activeSource || rgbSurface.closing ||
                            !playbackController.active || playbackController.pendingOp==="stop") return;
                        var shown=front?prrB:prrA;
                        if (String(shown.source)===want && shown.status===Image.Ready) return;
                        var t=Date.now();
                        catchingUp=true;
                        try { next(); } finally { catchingUp=false; }
                        ++root.sdrWakes;
                        root.sdrWakeMax=Math.max(root.sdrWakeMax,Date.now()-t);
                    }
