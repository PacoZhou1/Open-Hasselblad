    QtObject {
        id: sixPrefs
        readonly property string uri: "file:///blackbox/x2v-native-20261011/product/drive-six.enabled"
        property int serial: 0
        property int saved: -1
        function read(token, expected) {
            var x=new XMLHttpRequest()
            x.open("GET",uri)
            x.onreadystatechange=function() {
                if (x.readyState!==4 || token!==sixPrefs.serial) return
                var value=(x.status===0 || x.status===200) ? String(x.responseText || "").trim() : ""
                if (expected>=0 && value!==String(expected)) {
                    root.sixNotice("未能记住驱动模式")
                    return
                }
                sixPrefs.saved=value==="1" ? 1 : 0
                sixPrefs.restore()
            }
            x.send()
        }
        function restore() {
            if (saved<0 || !rec.fresh || rec.bootPending || modeTransition.active) return
            if (rec.mode==="photo" && (!root.stillReady || !sixDrive.photo || !sixDrive.awake)) return
            sixDrive.readSelection(saved===1)
        }
        function save(value) {
            var t=++serial, want=value?1:0
            var x=new XMLHttpRequest()
            x.open("PUT",uri)
            x.onreadystatechange=function() {
                if (x.readyState===4 && t===sixPrefs.serial) sixPrefs.read(t,want)
            }
            x.send(String(want)+"\n")
        }
        Component.onCompleted: Qt.callLater(function(){ sixPrefs.read(++sixPrefs.serial,-1) })
    }
    function sixNotice(text) {
        if (sixWaiting) return
        sixTip=text
        sixFinished.restart()
    }
    SixDrive {
        id: sixDrive
        camera: FocusProxy.Camera
        focusView: liveviewLoader.item ? liveviewLoader.item.viewModel : null
        prefs: sixPrefs
        available: root.sixAvailable
        guardMode: HblmTypes.E_DriveModes_SelfTimer
        requestedOverride: HblmTypes.E_CameraKeyOption_Override
        keepSession: HblmTypes.E_SessionOptions_KeepSession
        guardAllowed: Number.isInteger(Number(FocusProxy.System.debug_options)) &&
            (Number(FocusProxy.System.debug_options)&2097152)===0 &&
            (FocusProxy.Camera.enabled_drive_modes & (1<<guardMode))!==0
        video: recorder.videoMode
        awake: FocusProxy.System.system_state===HblmTypes.E_SystemState_Active
        photo: rec.session==="down" && rec.mode==="photo" && !video
        photoReady: root.sixAllowed
        busy: rec.busy || rec.usbHold || root.isUsbQuestion || !rec.fresh
        captureBusy: root.sixWaiting
        onScreen: root.stockState()==="liveview" && !root.settingsOpen && !videoGallery.visible &&
            !drive.driveVisible && !modeTransition.active
        onRequestPhoto: recorder.setVideoMode(false)
        onRequestExposure: root.askSix(true)
        onTelemetry: (action)=>root.uiLog("six_drive",{action:action,route:root.inputRoute})
        onNotify: (message)=>root.sixNotice(message)
    }
    Timer {
        interval:400; repeat:true; running: !sixDrive.readyPreference && sixPrefs.saved>=0
        onTriggered: sixPrefs.restore()
    }
    function consumeSixKey(event,released) {
        if (!event || !sixDrive.selected || !sixDrive.photo) return false
        var half=bodyKeys.isHalfPressEvent(event)
        if (!half && !bodyKeys.isFullPressEvent(event)) return false
        if (half && !sixDrive.onScreen && !released && !sixDrive.captureBusy) {
            if (!event.isAutoRepeat) { sixDrive.halfHeld=true; sixDrive.inhibited=true }
            if (event.isAutoRepeat || root.isUsbQuestion || drive.driveVisible || modeTransition.active ||
                    root.settingsOpen || !mainContentLoader.item ||
                    !mainContentLoader.item.returnFromVideoMenu()) return false
            // Returning to the finder is a separate gesture. Even if the user
            // bottoms the shutter in the same motion, don't start a group.
            event.accepted=true
            return true
        }
        if (!sixDrive.press(half,released,!!event.isAutoRepeat)) return false
        event.accepted=true
        return true
    }
