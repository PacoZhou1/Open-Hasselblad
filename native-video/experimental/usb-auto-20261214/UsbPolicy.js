// One decision per native USB prompt; never acknowledge another error.
// A busy, lent, or already-consumed prompt must not act after a later stop.
function advance(previous, event) {
    if (!event.connected) return {begin:0,done:false,accept:false}
    var start=previous.begin || event.now
    var stop={begin:start,done:true,accept:false}
    if (previous.done || event.now<start || event.now-start>3500) return stop
    if (event.conflict || event.busy || event.lent || (event.known && !event.enabled)) return stop
    if (!event.known || !event.visible || !event.storageReady || !event.liveReceipt) {
        return {begin:start,done:false,accept:false}
    }
    return {begin:start,done:true,accept:true}
}
