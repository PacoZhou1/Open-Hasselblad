    property int graceCount: 0
    property int expiredCount: 0
    property int resumedCount: 0
    property int longestGap: 0
    function transitionRequested() {
        return !!producer && !producer.closing && !!producer.session &&
            ["pause","resume","seek"].indexOf(producer.session.pendingOp)>=0;
    }
    function enterGap(why) {
        if (retired) return;
        var manual=transitionRequested() && control.sameClip(snap) && control.pageOK;
        if (manual) control.renew(surface);
        resetPairs();
        if (gap.running && (!manual || gap.operation)) return;
        if (manual) ++graceCount;
        gapStart=Date.now();
        gap.operation=manual;
        gap.interval=manual?2600:900;
        gap.restart();
        markMotion(manual?"pending-"+producer.session.pendingOp:why);
    }
    Timer {
        id:gap
        property bool operation:false
        interval:900
        onTriggered: if(!surface.retired && surface.control)
            surface.control.leave(operation?"transition-timeout":"no-fresh-pair")
    }
    Timer {
        id:age
        onTriggered: if (!surface.retired && surface.front && surface.front.packet.motion===true) {
            ++surface.expiredCount;
            surface.expiring=true;
            surface.confirmed=false;
            if (!gap.running) {
                surface.gapStart=Date.now();
                gap.operation=false;
                gap.interval=900;
                gap.start();
            }
        }
    }
