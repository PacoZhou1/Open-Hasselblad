.pragma library

// The session initializes zero before the source starts. A new GUI first reads
// a baseline, never replays a count left by an already-running source.
function create() { return {pid: 0, count: null, ready: false}; }
function reset(state, pid) {
    state.pid = pid;
    state.count = null;
    state.ready = false;
}
function observe(state, pid, status, text) {
    var result = {press: false, count: null, edges: 0};
    if (!(pid > 0) || pid !== state.pid || (status !== 0 && status !== 200)) return result;
    var word = String(text === null || text === undefined ? "" : text).trim();
    if (!/^(0|[1-9][0-9]*)$/.test(word)) return result;
    var count = Number(word);
    if (!Number.isInteger(count) || count < 0 || count > 4294967295) return result;
    result.count = count;
    if (state.count !== null && count > state.count) {
        result.press = true;
        result.edges = count - state.count;
    }
    // Empty/error reads never disarm or reset a valid baseline. A backwards
    // counter is a new baseline, not a synthetic button press.
    state.count = count;
    state.ready = true;
    return result;
}
