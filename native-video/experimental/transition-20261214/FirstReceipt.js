// Receipt is advisory for the red tally only; never drives user commands.
function ticket(text, id, pid) {
    if (!text || !id || !(pid>1)) return null
    var t=/^([A-Za-z0-9_-]{1,64}) ([1-9][0-9]{0,7}) ([1-9][0-9]{0,9}) (\/mnt\/media_rw\/ssd\/X2V_RAW\/\.x2v-staging\/X2V_PRR_[0-9]{8}_[0-9]{6}(?:_[1-9][0-9]{0,2})?)\n$/.exec(text)
    if (!t || t[1]!==id || Number(t[2])!==pid) return null
    return {id:t[1],pid:pid,seq:Number(t[3]),clip:t[4]}
}
function validate(p, v, id, pid, profile, uptime) {
    if (!p || p.id!==id || p.pid!==pid || !v || v.schema!==1 || v.state!=="recording" ||
        v.guard!==1 || v.encoder_ready!==1 || v.error!==0 || v.codec!=="prores_raw" ||
        v.seq_ack!==p.seq || v.clip!==p.clip || !Number.isSafeInteger(v.bytes) || !(v.bytes>0) || !Number.isInteger(v.written) ||
        !(v.written>0) || !Number.isInteger(v.submitted) || !Number.isInteger(v.harvested) || v.submitted<v.written || v.harvested<v.written ||
        !Number.isInteger(v.uptime_ms) || !Number.isInteger(uptime) ||
        Math.abs(v.uptime_ms-uptime*1000)>2800) return 0
    if (profile==="raw_3920_2946_30" && v.token==="GROUP13_MODE21D30_PRR_AF_V1") return v.written
    if (profile==="raw_3920_2946_25" && v.token==="GROUP13_MODE21C25_PRR_AF_V1") return v.written
    if (profile==="raw_3920_2946_24" && v.token==="GROUP13_MODE21C24_PRR_RESIDENT_V1") return v.written
    return 0
}
