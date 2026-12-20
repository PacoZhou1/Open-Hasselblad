"""Independent opt-in D2 transforms. Never read or write a release from here."""


def once(source, old, new):
    if source.count(old) != 1:
        raise ValueError("wrong base or duplicate transform: " + repr(old[:76]))
    return source.replace(old, new)


def tracker(source):
    source = once(source, '    property bool prefWriting: false\n', '''    property bool prefWriting: false
    property int prefRequestPid: 0
    property int prefMisses: 0
''')
    source = once(source, '        prefId=String(Date.now())', '''        root.prefRequestPid=root.expectedSourcePid;
        root.prefMisses=0;
        prefId=String(Date.now())''')
    source = once(source, '        if (!prefId) return;\n', '''        if (!prefId) return;
        // A user intent may arrive before the first published source.
        if (root.prefRequestPid===0) {
            if (!(root.expectedSourcePid>0)) return;
            root.prefRequestPid=root.expectedSourcePid;
        }
        if (root.prefRequestPid>0 && root.prefRequestPid!==root.expectedSourcePid) {
            // A gap is not a replacement; never send to a new service.
            if (root.expectedSourcePid>0) { root.prefId="";root.prefWritten=false; }
            return;
        }
''')
    return once(source, '''            if (root.prefId===id && String(text||"").trim()===id) {
                root.prefId="";root.prefWritten=false;
                root.dispatch({type:"preference_ack"});
            }''', '''            if (root.prefId!==id || root.prefRequestPid!==root.expectedSourcePid) return;
            if ((status===0 || status===200) && String(text||"").trim()===id) {
                root.prefId="";root.prefWritten=false;
                root.dispatch({type:"preference_ack"});
                return;
            }
            // Qt reports 0 even when the local PUT did not create the file.
            // Probe only on missing ACK; a durable request needs no rewrite.
            // Reuse its channel and its original id for daemon deduplication.
            if (++root.prefMisses<5 || !(root.prefRequestPid>0)) return;
            root.prefMisses=0;
            FileRequests.read("vot-pref-request",root.preferenceFileBase+"vot-pref-request",function(rc,body) {
                if (root.prefId!==id || root.prefRequestPid!==root.expectedSourcePid) return;
                if ((rc===0 || rc===200) && String(body||"").trim()!==root.prefBody.trim())
                    root.prefWritten=false;
            });''')


def context(source):
    source = once(source, '        var sent=root.lastAfContext;', '''        var sent=root.lastAfContext;
        var sentGeneration=root.afWriteGeneration;''')
    return once(source, '            if (ok) { root.afContextWritten=sent;', '''            // Do not carry a readback across source loss or replacement.
            if (sentGeneration!==root.afWriteGeneration) root.afContextRetryAt=0;
            else if (ok) { root.afContextWritten=sent;''')


TRANSFORMS = {"VideoTouchTracking.qml": tracker, "main.qml": context}
