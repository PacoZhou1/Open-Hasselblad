
// Display-only. No control, USB, shutter or state-change decision uses this value.
function rateFor(p) {
    return p==="raw_3920_2946_30" ? 30 : p==="raw_3920_2946_25" ? 25 :
           p==="raw_3920_2946_24" ? 24 : 0
}
function clockCount(ticket, r, rate, prev) {
    if (!ticket || !r || r.schema!==1 || r.codec!=="prores_raw" || r.state!=="recording" ||
        !Number.isSafeInteger(ticket.seq) || ticket.seq!==r.seq_ack || ticket.clip!==r.clip ||
        r.guard!==1 || r.encoder_ready!==1 || r.error!==0 ||
        !Number.isSafeInteger(r.written) || r.written<1 ||
        !Number.isSafeInteger(r.bytes) || r.bytes<1 ||
        !Number.isSafeInteger(r.harvested) || r.harvested<r.written ||
        !Number.isSafeInteger(r.submitted) || r.submitted<r.harvested ||
        !Number.isSafeInteger(r.uptime_ms) || r.uptime_ms<=ticket.sourceBase ||
        (prev && (prev.written>r.written || prev.uptime_ms>r.uptime_ms || prev.bytes>r.bytes))) return 0
    if ((rate===30 && r.token==="GROUP13_MODE21D30_PRR_AF_V1") ||
        (rate===25 && r.token==="GROUP13_MODE21C25_PRR_AF_V1") ||
        (rate===24 && r.token==="GROUP13_MODE21C24_PRR_RESIDENT_V1")) return r.written
    return 0
}

function updateProof(ticket, rate, last, v, now) {
    if (!Number.isSafeInteger(now) || now<=0 || (last && now<last.at)) return null
    var n=clockCount(ticket,v,rate,last)
    if (!n) return null
    // Two distinct, monotonic, durable writes; rereading a stale packet can
    // never create or prolong progress. A delayed poll must reacquire proof.
    if (last && n===last.written)
        return last.bytes===v.bytes ? last : null
    if(last && (v.bytes<=last.bytes || v.uptime_ms<=last.uptime_ms)) return null
    var advancing=!!last && now-last.at<=1400 && v.uptime_ms-last.uptime_ms<=1600
    return {written:n,bytes:v.bytes,uptime_ms:v.uptime_ms,at:now,live:advancing}
}
function displayable(proof, now, supervisorAt) {
    return !!proof && proof.live && now>=proof.at && now-proof.at<=1400 &&
           supervisorAt>0 && now>=supervisorAt && now-supervisorAt<6000
}
