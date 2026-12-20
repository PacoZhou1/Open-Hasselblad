"""Pure A4/A5 QML transforms. Apply after player_ui, before packaging hashes."""

def one(s, a, b):
    if s.count(a) != 1:
        raise ValueError("unexpected QML anchor: " + a)
    return s.replace(a, b)


def controls(s):
    s = one(s, '(player.phase === "paused" && player.canResume))',
            '(player.phase === "paused" && player.canResume) ||\n         (player.phase === "ended" && player.canSeek))')
    return one(s, 'player.phase === "playing" ? "暂停" : "播放"',
               'player.phase === "playing" ? "暂停" : player.phase === "ended" && player.canSeek ? "重播" : "播放"')


def session(s):
    # Reopen through the normal session/sequence/stop barrier. A failed stop
    # cancels pendingOpenId, so a late reply cannot restart after leaving.
    return one(s, '        var op = phase === "playing" && canPause ? "pause" :',
               '''        if (phase === "ended" && canSeek && selectedClip) {
            pendingOpenId = selectedClip.id;
            return stop(true);
        }
        var op = phase === "playing" && canPause ? "pause" :''')


def gallery(s):
    return one(s, 'visible: session.phase !== "playing" && session.phase !== "paused"',
               'visible: session.phase !== "playing" && session.phase !== "paused" && !(session.phase === "ended" && session.canSeek)')


def surface(s):
    # Track /state independently of the serial fast path. A live but stalled
    # playing snapshot must not keep this watchdog alive.
    s = one(s, '    function retire() {', '''    property int lastPolledGeneration: -1
    Timer {
        id: heartbeat
        interval: root.commandDeadlineMs
        repeat: false
        onTriggered: root.commandFailed("回放连接中断，请返回重试")
    }
    function retire() {
        heartbeat.stop();
        lastPolledGeneration = -1;''')
    return one(s, '        if (phase !== "loading") deadline.stop();',
               '''        if (phase !== "loading") deadline.stop();
        if (phase === "paused" || phase === "playing") {
            if (phase === "paused" || lastPhase !== "playing" || !heartbeat.running ||
                st.generation !== lastPolledGeneration) heartbeat.restart();
            lastPolledGeneration = st.generation;
        } else if (phase !== "loading") heartbeat.stop();''')


METER = '''    // Diagnostic lease at clip open only. No per-frame I/O, logging or images.
    property bool measurePrr: false
    property int prrRequested: 0
    property int prrLoaded: 0
    property int prrErrors: 0
    property int prrSwaps: 0
    property int prrLatest: 0
    property int prrPresented: 0
    property double prrOpened: 0
    property double prrFirst: 0
    property double prrLast: 0
    property double prrMaxGap: 0
    property bool prrInterrupted: false
    Connections {
        target: rgbSurface
        function onActiveSourceChanged() {
            root.measurePrr = !!rgbSurface.activeSource && Date.now() < root.telemetryUntil;
            if (!root.measurePrr) return;
            root.prrRequested = root.prrLoaded = root.prrErrors = root.prrSwaps = 0;
            root.prrLatest = root.prrPresented = 0;
            root.prrFirst = root.prrLast = root.prrMaxGap = 0;
            root.prrInterrupted = false;
            root.prrOpened = Date.now();
        }
        function onFrameUrlChanged() {
            if (root.measurePrr && rgbSurface.frameUrl) ++root.prrRequested;
        }
    }
    Connections {
        target: playbackController
        function onPendingOpChanged() {
            if (root.measurePrr && ["seek","pause","resume"].indexOf(playbackController.pendingOp) >= 0)
                root.prrInterrupted = true;
        }
    }
    Connections {
        target: root
        enabled: root.measurePrr && videoGallery.visible
        function onFrameSwapped() {
            if (!root.measurePrr || root.prrLatest <= root.prrPresented) return;
            var t=Date.now();
            if (!root.prrFirst) root.prrFirst=t;
            else root.prrMaxGap=Math.max(root.prrMaxGap, t-root.prrLast);
            root.prrLast=t;
            root.prrPresented=root.prrLatest;
            ++root.prrSwaps;
        }
    }
    function prrMeter() {
        var span=prrLast-prrFirst;
        return {active:measurePrr, interrupted:prrInterrupted, requested:prrRequested,
                loaded:prrLoaded, errors:prrErrors, swaps:prrSwaps,
                firstMs:prrFirst ? prrFirst-prrOpened : -1, playMs:span,
                maxGapMs:prrMaxGap, last:prrPresented, generation:rgbSurface.lastGeneration,
                fps:span>0 && !prrInterrupted ? 1000*(prrSwaps-1)/span : null};
    }
'''


def main(s):
    mark = '    PrrFrameSurface {\n        id: rgbSurface'
    s = one(s, mark, METER + mark)
    s = one(s, 'if (img === (front ? prrA : prrB) && img.status === Image.Ready) front = img === prrB ? 1 : 0;',
        '''if (img === (front ? prrA : prrB) && img.status === Image.Ready) {
                            front = img === prrB ? 1 : 0;
                            if (root.measurePrr) {
                                ++root.prrLoaded;
                                root.prrLatest = Number(String(img.source).split("?").pop());
                            }
                        } else if (root.measurePrr && img.status === Image.Error) ++root.prrErrors;''')
    s = one(s, 'rawHighValid: root.rawExposureStatus.highValid, rawHigh:',
            'rawLowValid: root.rawExposureStatus.lowValid, rawLow: root.rawExposureStatus.low, rawHighValid: root.rawExposureStatus.highValid, rawHigh:')
    return one(s, 'canPause: playbackController.canPause, canResume: playbackController.canResume,',
               '''canPause: playbackController.canPause, canResume: playbackController.canResume,
                 canSeek: playbackController.canSeek, playPosition: playbackController.position,
                 playDuration: playbackController.duration, playPending: playbackController.pendingOp,
                 prrMeter: root.prrMeter(),''')


TRANSFORMS = {"VideoPlaybackControls.qml": controls, "VideoGallery.qml": gallery,
              "PlaybackSession.qml": session, "PrrFrameSurface.qml": surface, "main.qml": main}


def transform(name, source):
    return TRANSFORMS[name](source)
