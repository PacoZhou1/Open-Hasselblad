import QtQuick

QtObject {
    id: prefs
    objectName: "x2vVideoPreferences"
    readonly property var guides: [
        { id: "open",  title: "Open Gate", ratio: 0 },
        { id: "16x9",  title: "16:9",     ratio: 16/9 },
        { id: "2x1",   title: "2:1",      ratio: 2 },
        { id: "21x9",  title: "21:9",     ratio: 21/9 }
    ]
    readonly property string path: "file:///blackbox/x2v-native-20261011/product/video-framing.conf"
    property int guideIndex: 0
    readonly property var guide: guides[guideIndex]
    property bool manualOnEntry: false
    property bool ready: false
    property bool saving: false
    property bool failed: false
    readonly property bool editable: ready && !saving

    function readBack(expected) {
        var x = new XMLHttpRequest()
        x.open("GET", path)
        x.onreadystatechange = function() {
            if (x.readyState !== 4) return
            var text = (x.status === 0 || x.status === 200) ? String(x.responseText || "").trim() : ""
            var choice = -1
            for (var i=0; i<prefs.guides.length; ++i) {
                var prefix = "v1 " + prefs.guides[i].id + " "
                if (text === prefix+"0" || text === prefix+"1") choice = i
            }
            prefs.guideIndex = choice < 0 ? 0 : choice
            prefs.manualOnEntry = choice >= 0 && text.slice(-1) === "1"
            prefs.failed = !!expected && text !== expected
            prefs.ready = true
            prefs.saving = false
        }
        x.send()
    }
    function save(index, manual) {
        if (!editable || !Number.isInteger(index) || index < 0 || index >= guides.length) return false
        if (guideIndex === index && manualOnEntry === manual && !failed) return true
        var value = "v1 " + guides[index].id + (manual ? " 1" : " 0")
        saving = true
        failed = false
        var x = new XMLHttpRequest()
        x.open("PUT", path)
        x.onreadystatechange = function() {
            if (x.readyState === 4) prefs.readBack(value)
        }
        x.send(value + "\n")
        return true
    }
    Component.onCompleted: readBack("")
}
