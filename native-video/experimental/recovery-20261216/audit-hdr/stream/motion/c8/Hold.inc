    property bool revealed:false
    property int graceCount:0
    property int expiredCount:0
    property int resumedCount:0
    property int longestGap:0
    property int sceneChanges:0
    property int effectChanges:0
    property int foregroundChanges:0
    property int visibleAborts:0
    property double presentedAt:0
    function keepPresented(why) {
        if (retired) return;
        var manual=!!producer && !producer.closing && producer.session &&
            ["pause","resume","seek"].indexOf(producer.session.pendingOp)>=0 &&
            control.sameClip(snap) && control.pageOK;
        if (manual) control.renew(surface);
        loading.stop();
        age.stop();
        dropQueued();
        if (pending) {
            var old=pending;
            pending=null;
            old.retire();
        }
        if (front && front.packet.motion!==true && front.loaded && !front.handedBack &&
            front.packet.serial===lastPresent && revealed) {
            // Single-slot producer: seek needs its file back. Both Images
            // remain resident and their unique URLs are never reloaded.
            front.handedBack=true;
            producer.releaseHdr(front.packet.serial);
        }
        if (gap.running && (!manual || gap.operation)) return;
        if (manual) ++graceCount;
        gapStart=Date.now();
        gap.operation=!!manual;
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
            if (!gap.running) {
                surface.gapStart=Date.now();
                gap.operation=false;
                gap.interval=900;
                gap.start();
            }
        }
    }
