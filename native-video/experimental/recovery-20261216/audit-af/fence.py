"""Follow-on transforms for af.main()/af.tracker() output from A6 onward.
No device/network calls.
"""


def one(source, old, new):
    if source.count(old) != 1:
        raise ValueError('unexpected source: ' + old)
    return source.replace(old, new)


def main(s):
    s = one(s, '    property int publishedSourcePid: 0',
            '''    property int afLastPositiveSourcePid: 0
    property int publishedSourcePid: 0''')
    return one(s, '        if (publishedSourcePid>0) votRecoveryHold=false;',
               '''        // A missing receipt is not evidence of a replacement service.
        afQuietObservation=null;
        afWriteGeneration++;
        if (publishedSourcePid>0) {
            if (afLastPositiveSourcePid>0 && afLastPositiveSourcePid!==publishedSourcePid)
                votRecoveryHold=false;
            afLastPositiveSourcePid=publishedSourcePid;
        }''')


def tracker(s):
    return one(s, '        if (root.ownsInput || !root.viewModel) return null;',
               '''        // Idle(1) must be explicit. Missing proxy properties cannot
        // establish a completed native stop for an abandoned lease.
        if (root.ownsInput || !root.viewModel || Camera.af_status!==1 ||
            Camera.find_focus_active!==false || Camera.find_focus_extended_active!==false ||
            Camera.start_session_active!==false || Camera.stop_session_active!==false)
            return null;''')
