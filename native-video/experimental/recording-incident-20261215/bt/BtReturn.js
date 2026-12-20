// A Bluetooth prompt is a stock modal. We only remember a possible return.
// No code in this module issues camera commands, impersonates shutter input,
// changes pairing, or stores a preference.
function arm(previous, current, v, ms) {
    if (previous !== 'liveview' || current !== 'bt_connection_request' ||
        !valid(v) || !Number.isSafeInteger(ms) || ms <= 0) return null
    return {at:ms, pid:v.pid, profile:v.profile, phase:v.phase,
            command:v.command, gesture:v.gesture, returned:0}
}
function valid(v) {
    return !!v && v.video === true && v.up === true &&
        Number.isSafeInteger(v.pid) && v.pid > 1 &&
        /^raw_3920_2946_(24|25|30)$/.test(v.profile) &&
        (v.phase === 'idle' || v.phase === 'saved') &&
        Number.isSafeInteger(v.command) && Number.isSafeInteger(v.gesture) &&
        v.routedAway === false
}
function owned(m, v, ms) {
    return !!m && valid(v) && v.pid === m.pid && v.profile === m.profile &&
        v.phase === m.phase && m.command === v.command && m.gesture === v.gesture &&
        Number.isSafeInteger(ms) && ms >= m.at && ms - m.at < 60000
}
function leave(m, previous, current, v, ms) {
    if (!owned(m,v,ms) || m.returned !== 0 ||
        previous !== 'bt_connection_request' || current !== 'control_screen') return null
    return {at:m.at, pid:m.pid, profile:m.profile, phase:m.phase,
            command:m.command, gesture:m.gesture, returned:ms}
}
function step(m, current, v, ms) {
    if (!owned(m,v,ms) || current !== 'control_screen' ||
        !m.returned || ms < m.returned || ms - m.returned >= 2200) return 'discard'
    // Qt can publish the page before the stock modal releases focus.
    return v.ready === true ? 'request' : 'wait'
}
