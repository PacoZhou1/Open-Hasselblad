    property bool sixAvailable: false
    property bool stillReady: false
    property string sixTicket: ""
    property string sixStep: ""
    property string sixTip: ""
    property bool sixWaiting: false
    readonly property bool sixAllowed: sixAvailable && !recorder.videoMode && rec.mode==="photo" &&
        rec.session==="down" && rec.fresh && stillReady && !rec.busy && !rec.usbHold &&
        !isUsbQuestion && !videoGallery.visible && !root.sixWaiting
    function askSix() {
        if (!sixAllowed) return
        sixFinished.stop()
        sixTip=""
        sixStep="setup"
        sixWaiting=true
        sixTicket=writeCmd("still_six")
        sixTimeout.restart()
        if (experimentalUiLoader.item) experimentalUiLoader.item.experimentalOpen=false
    }
    function sixDone(note) {
        sixTimeout.stop()
        sixWaiting=false
        sixTip=note
        sixTicket=""
        sixFinished.restart()
    }
    function reviewSix(v) {
        sixAvailable=v.six_available===true
        stillReady=v.photo_ready===true && v.job_kind==="" && v.boot_pending===0
        if (v.job_kind==="six" && v.six_ticket && rec.fresh) {
            sixTicket=v.six_ticket
            sixWaiting=true
            sixStep=v.six_stage || "setup"
            sixTimeout.restart()
            return
        }
        if (!sixWaiting || v.six_ticket!==sixTicket || v.six_stage!=="done") return
        switch(v.six_rc) {
        case 0: sixDone("DNG 已保存至 SSD / X2V_400MP"); break
        case 31: sixDone("画面未对齐，已保留 6 张 RAW"); break
        case 32: sixDone("DNG 未保存，已保留 6 张 RAW"); break
        case 33: sixDone("已恢复拍照设置"); break
        case 71: sixDone("拍照设置未恢复，请重启相机"); break
        case 10: sixDone("请检查内置存储和机身状态"); break
        case 11: sixDone("请选单张拍摄并返回取景"); break
        default: sixDone("拍摄未完成，请检查原片"); break
        }
    }
    Timer {
        id: sixTimeout; interval: 9000
        onTriggered: root.sixDone("未收到进度，请检查原片")
    }
    Timer { id: sixFinished; interval: 7500; onTriggered: root.sixTip="" }
    Item {
        z: 100003
        anchors.fill: parent
        visible: (root.sixWaiting || root.sixTip!=="") && !root.isUsbQuestion &&
                !recorder.videoMode && !modeTransition.active
        MouseArea { anchors.fill: parent; enabled: root.sixWaiting }
        Rectangle {
            width: sixText.implicitWidth+78; height: 92; radius: 5
            anchors.horizontalCenter: parent.horizontalCenter
            y: Math.round((parent.height-height)*0.45)
            color: "#e6000000"; border.color: "#777"; border.width: 1
            Text {
                id: sixText
                anchors.centerIn: parent
                font.pixelSize: 31; color: "white"
                text: !root.sixWaiting ? root.sixTip :
                    root.sixStep==="merge" || root.sixStep==="align" ? "正在合成 DNG，请勿关机" :
                    root.sixStep==="restore" ? "正在恢复拍照设置" :
                    root.sixStep==="capture" ? "正在拍摄 6 张 RAW，请保持静止" : "正在准备拍摄"
            }
            Rectangle {
                visible: root.sixWaiting
                anchors.bottom: parent.bottom; height: 3; width: parent.width/4
                color: "#FF7A36"
                SequentialAnimation on x {
                    running: root.sixWaiting; loops: Animation.Infinite
                    NumberAnimation { from: 0; to: (sixText.implicitWidth+78)*0.75; duration: 1000 }
                    NumberAnimation { to: 0; duration: 1000 }
                }
            }
            MouseArea {
                anchors.fill: parent; enabled: !root.sixWaiting
                onClicked: root.sixTip=""
            }
        }
    }
