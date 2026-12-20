"""Pure B5 text transformation. Caller owns the strings. No package/files touched."""
from pathlib import Path

GUARD=Path(__file__).with_name('HighlightGuard.js')
BLOCK="""
    property var rawGuardState: null
    property double rawGuardBeganMs: 0
    readonly property bool rawGuardRunning: root.rawHistogramEnabled && recorder.videoMode &&
        rec.session==="up" && rec.phase==="recording" && rec.fresh && !rec.usbHold &&
        !modeTransition.active && recorder.rawRate>0 && root.publishedSourcePid>0
    onRawGuardRunningChanged: {
        root.rawGuardState=null;
        root.rawGuardBeganMs=rawGuardRunning ? Date.now() : 0;
    }
    readonly property var rawGuardContext: ({pid:root.publishedSourcePid, fps:recorder.rawRate,
        running:root.rawGuardRunning, beganMs:root.rawGuardBeganMs})
    readonly property var rawGuardStatus: ExposureAssistData.guardCurrent(
        root.rawGuardState,root.rawExposureNow,root.rawGuardContext)
"""
UPDATE="""
        // Existing status binding consumes this delivery. No secondary read.
        if (root.rawGuardRunning)
            root.rawGuardState=ExposureAssistData.guardAccept(raw,Date.now(),
                root.rawGuardContext,root.rawExposureStatus,root.rawGuardState);
"""


def bind_guard(main,decoder):
    assert 'function guardAccept(' not in decoder and 'rawGuardRunning' not in main
    anchor='    property int rawExposureGeneration: 0\n'
    reset='        root.rawExposureGeneration++;\n'
    accept='        root.rawExposureFrame=raw;\n'
    for old,new in [(anchor,anchor+BLOCK),(reset,reset+'        root.rawGuardState=null;\n'),
                    (accept,accept+UPDATE)]:
        assert main.count(old)==1,old
        main=main.replace(old,new)
    return main,decoder.rstrip()+'\n\n'+GUARD.read_text()
