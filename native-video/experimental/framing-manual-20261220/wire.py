"""Render patches only against the pinned A1 resource tree. Do not edit release archives."""
from pathlib import Path
import json
import re

HERE = Path(__file__).resolve().parent


def once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f'Expected one {old[:80]!r}, got {text.count(old)}')
    return text.replace(old, new)


def inc(name):
    return (HERE / name).read_text().rstrip()


def settings(q):
    q = once(q, 'property var profiles: null',
             'property var profiles: null\n    property var videoPrefs: null')
    q = once(q, '["fps", "format"].indexOf', '["fps", "format", "guide"].indexOf')
    q = once(q, 'text: [{text: root.page === "fps"', 'text: [{text: root.page === "guide" ? "构图安全区" : root.page === "fps"')
    q = once(q, 'if (!visible) { sixConfirm=false;', 'if (!visible) { page=""; sixConfirm=false;')
    q = once(q, 'visible: !!root.page', 'visible: !!root.page && root.page !== "guide"')
    q = once(q, '    Loader {\n        id: durationLoader', inc('guide_page.inc')+'\n    Loader {\n        id: durationLoader')
    # Give each previous row a stable identity. Insertions must not renumber the
    # native RAW, USB or six-shot actions.
    start = q.index('            model: ["分辨率"')
    end = q.index('    Column {\n        y: header.height', start)
    rows = q[start:end]
    labels = json.loads(rows.splitlines()[0].split('model: ', 1)[1])
    keys = ['size','fps','raw','format','duration','histogram','ibis','gyro','phocus','six','status']
    assert len(labels) == len(keys) and labels[9] == '4 亿像素合成'
    items = list(zip(keys, labels))
    items[5:5] = [('guide','构图安全区'), ('manual','进入视频自动切至 M 档和手动 ISO')]
    model = ',\n'.join('                {key: "' + k + '", title: "' + title + '"}' for k, title in items)
    rows = once(rows, rows.splitlines()[0], '            model: [\n'+model+'\n            ]')
    rows = once(rows, '''                required property int index
                required property string modelData''', '''                required property var modelData
                readonly property string fieldKey: modelData.key
                readonly property bool preferenceRow: fieldKey === "guide" || fieldKey === "manual"
                readonly property bool showSwitch: ["raw","histogram","ibis","gyro","phocus","manual"].indexOf(fieldKey) >= 0
                readonly property bool rowEnabled: root.editable && (!preferenceRow || (!!root.videoPrefs && root.videoPrefs.editable))
                objectName: "x2vOption_" + fieldKey''')
    rows = once(rows, 'text: parent.modelData;', 'text: parent.modelData.title;')
    rows = once(rows, 'visible: index !== 2 && index !== 5 && index !== 6 && index !== 7 && index !== 8',
                'visible: !parent.showSwitch')
    rows = once(rows, 'visible: index === 2 || index === 5 || index === 6 || index === 7 || index === 8',
                'visible: parent.showSwitch')
    rows = once(rows, 'property bool openable: index', 'property bool openable: fieldKey === "guide" || index')
    rows = once(rows, 'text: index === 9', '''text: fieldKey === "guide" ? (root.videoPrefs ? root.videoPrefs.guide.title : "—")
                        : index === 9''')
    rows = once(rows, 'value: index === 8', 'value: fieldKey === "manual" ? !!root.videoPrefs && root.videoPrefs.manualOnEntry : index === 8')
    rows = once(rows, 'itemEnabled: root.editable', 'itemEnabled: parent.rowEnabled')
    rows = once(rows, 'enabled: root.editable && index', 'enabled: parent.rowEnabled && index')
    rows = once(rows, 'if (index === 1) root.openPage', '''if (fieldKey === "guide") root.openPage("guide");
                        else if (fieldKey === "manual") root.videoPrefs.save(root.videoPrefs.guideIndex, !root.videoPrefs.manualOnEntry);
                        else if (index === 1) root.openPage''')
    rows = re.sub(r'\bindex ([!=]==) ([0-9]+)\b', lambda m: f'fieldKey {m[1]} "{keys[int(m[2])]}"', rows)
    assert not re.search(r'\bindex\b', rows)
    return q[:start]+rows+q[end:]


def tabs(q):
    # Keep the lower edge of the 16:9 composition clear without shrinking
    # the touch targets on other ratios, photo, playback or magnification.
    q = once(q, '    property var nativeModel: null', '''    property int guideBand: 0
    readonly property int tabHeight: guideBand > 0 ? Math.max(84, Math.min(96, guideBand-8)) : 96
    property var nativeModel: null''')
    q = once(q, 'anchors.bottomMargin: 8; height: 96', 'anchors.bottomMargin: 8; height: root.tabHeight')
    return once(q, '/ 4; height: 96; color: tap', '/ 4; height: root.tabHeight; color: tap')


def ui(q):
    q = once(q, '    ExposureTouchTabs {', '    property int guideBand: 0\n    ExposureTouchTabs {\n        guideBand: root.guideBand')
    q = once(q, 'property var recordingProfiles:null', 'property var recordingProfiles:null\n    property var videoPrefs:null')
    return once(q, 'ExperimentalVideoSettings { id:settings', 'ExperimentalVideoSettings { id:settings\n        videoPrefs: root.videoPrefs')


def exposure(q):
    q = once(q, '    property bool videoAfNavigation: false',
             '''    property bool videoAfNavigation: false
    readonly property int videoCurrentSv: Camera.sv_current''')
    # The readback of shutter ownership can lag the first ready video frame.
    # Queue the existing request immediately; do not use the direct photo setter.
    q = once(q, '        videoExposureCommand = ExposureModeChange.request(', '''        queueVideoExposure(kind, value)
    }
    function queueVideoExposure(kind, value) {
        videoExposureCommand = ExposureModeChange.request(''')
    # Keep the existing AF release -> write -> acknowledgement -> shutter chain.
    q = once(q, 'var result = ExposureModeChange.step(root.videoExposureCommand, root.exposureSnapshot(), Date.now())',
             '''var cmd = root.videoExposureCommand
            var now = Date.now()
            if (cmd && cmd.entryPid && cmd.entryAllowed() && now < cmd.deadline &&
                    !cmd.entryReady()) return
            var result = cmd && cmd.entryPid && !cmd.entryAllowed()
                ? {action:"timeout"} : ExposureModeChange.step(cmd, root.exposureSnapshot(), now)
            if (cmd && cmd.entryPid && result.action === "done")
                result = {action: root.isFullAuto ? "wait" : cmd.entryIsoStep()}''')
    return once(q, 'root.videoExposureChangeFinished(result.action)',
                '''if (cmd && cmd.entryPid) cmd.entryFinished(result.action)
                root.videoExposureChangeFinished(result.action)''')


def main(q):
    q = once(q, '    Loader {\n        id: liveviewLoader', '''    VideoPreferences { id: videoPrefs }
    // Run only after the normal transition fence. A failed or unavailable
    // camera property must not strand the loading screen or USB handshake.
    function observeExposureVisit(v) {
        try {
            exposureVisit.observe(v, rec.fresh, Date.now())
        } catch (error) {
            exposureVisit.pending = false
            exposureVisit.restore = false
            root.uiLog("exposure_visit_error", {reason:String(error)})
        }
    }
    VideoExposureVisit {
        id: exposureVisit
        preferences: videoPrefs
        vm: liveviewLoader.item ? liveviewLoader.item.viewModel : null
        sourcePid: root.publishedSourcePid
        leaving: modeTransition.active && modeTransition.targetMode === "photo"
        blocked: !rec.fresh || rec.usbHold || root.isUsbQuestion || videoGallery.visible ||
                 root.settingsOpen || rec.phase === "starting" || rec.phase === "recording" ||
                 rec.phase === "finalizing" || rec.phase === "exiting"
        onAction: (reason) => {
            root.uiLog("exposure_visit", {result:reason})
            if ((reason === "manual_timeout" || reason === "entry_timeout") &&
                    !leaving && !blocked) manualEntryHint.restart()
        }
    }

    Timer { id: manualEntryHint; interval: 2400 }
    VideoFrameGuide {
        id: frameGuide
        anchors.fill: liveviewLoader
        scale: liveviewLoader.scale
        z: -0.5
        ratio: videoPrefs.guide.ratio
        visible: band > 0 && recorder.videoMode && rec.session === "up" &&
                 !modeTransition.active && !root.focusMagnify && !videoGallery.visible &&
                 !root.settingsOpen && !rec.usbHold && !drive.driveVisible &&
                 mainContentLoader.item && mainContentLoader.item.state === "liveview" &&
                 liveviewLoader.item && !liveviewLoader.item.viewModel.isZoomed
    }

    Loader {
        id: liveviewLoader''')
    q = once(q, '                nativeExposureModel: root.mainModel()', '''                guideBand: frameGuide.visible ? Math.round(frameGuide.band * liveviewLoader.scale) : 0
                nativeExposureModel: root.mainModel()''')
    q = once(q, 'rec.phase === "exiting" ? "正在返回拍照…" : ""',
             '''rec.phase === "exiting" ? "正在返回拍照…" :
                                            manualEntryHint.running && recorder.videoMode && rec.phase === "idle" ?
                                            "未确认 M 档或手动 ISO，请检查曝光设置" : ""''')
    # Ids are global inside main.qml but local property names shadow them.
    q = once(q, 'ExperimentalVideoUi {\n', 'ExperimentalVideoUi {\n                videoPrefs: root.framingPreferences\n')
    q = once(q, '    VideoPreferences { id: videoPrefs }',
             '    readonly property alias framingPreferences: videoPrefs\n    VideoPreferences { id: videoPrefs }')
    q = once(q, '            var id=root.writeCmd(value ? "video_on" : "video_off");',
             '''            if (value && !recorder.videoMode) exposureVisit.remember();
            var id=root.writeCmd(value ? "video_on" : "video_off");''')
    q = once(q, '            modeTransition.observe(v);',
             '''            modeTransition.observe(v);
            root.observeExposureVisit(v);''')
    q = once(q, '                 expMode: fv ?', '''                 guide: videoPrefs.guide.id, guideShown: frameGuide.visible, guideBand: frameGuide.band,
                 autoManual: videoPrefs.manualOnEntry, exposureVisit: exposureVisit.event,
                 svSelected: fv ? fv.svSelected : -1, svCurrent: fv ? fv.videoCurrentSv : -1,
                 autoIso: fv ? fv.isAutoIso : false, entrySv: exposureVisit.entrySv,
                 expMode: fv ?''')
    return q


TRANSFORMS = {
    'main.qml': main,
    'X2VLiveviewViewModel.qml': exposure,
    'ExposureTouchTabs.qml': tabs,
    'ExperimentalVideoUi.qml': ui,
    'ExperimentalVideoSettings.qml': settings,
}
EXTRA = ('VideoFrameGuide.qml', 'VideoPreferences.qml', 'VideoExposureVisit.qml')
