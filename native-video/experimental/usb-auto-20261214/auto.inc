    property bool autoPhocus: false
    property bool autoPhocusRead: false
    property bool autoPhocusWriting: false
    property int autoPhocusSequence: 0
    property var usbLatch: ({begin:0,done:false,accept:false})
    readonly property bool isUsbQuestion:
        Number((FocusProxy.ErrorControl.current_error || {})["CODE"]) === HblmTypes.E_ErrorCode_UsbConnected
    onIsUsbQuestionChanged: {
        if (!isUsbQuestion) usbLatch = ({begin:0,done:false,accept:false})
        else usbLatch = ({begin:Date.now(),done:!!((rec && rec.busy) || (playbackController && playbackController.active)),accept:false})
    }
    function readPhocusPreference(){
        var n=++root.autoPhocusSequence
        var x=new XMLHttpRequest()
        x.open("GET","file:///blackbox/x2v-native-20261011/product/auto-phocus.enabled")
        x.onreadystatechange=function(){
            if (x.readyState!==4 || n!==root.autoPhocusSequence) return
            root.autoPhocus=(x.status===0 || x.status===200) && String(x.responseText || "").trim()==="1"
            root.autoPhocusRead=true
            root.autoPhocusWriting=false
        }
        x.send()
    }
    function setPhocusPreference(enabled){
        if (!root.autoPhocusRead || root.autoPhocusWriting || rec.busy || root.isUsbQuestion) return
        root.autoPhocusWriting=true
        var x=new XMLHttpRequest()
        x.open("PUT","file:///blackbox/x2v-native-20261011/product/auto-phocus.enabled")
        x.onreadystatechange=function(){ if (x.readyState===4) root.readPhocusPreference() }
        x.send(enabled ? "1\n":"0\n")
    }
    function checkPhocus(v){
        if(!root.isUsbQuestion || root.usbLatch.done) return
        var vm=root.mainModel()
        var e=vm && vm.error
        var storage=FocusProxy.Storage
        var event={
            connected:root.isUsbQuestion, now:Date.now(),
            known:root.autoPhocusRead, enabled:root.autoPhocus,
            visible:root.stockState()==="usb_connected" && !!e && e.usbConnected===true &&
                    e.activeError===true && typeof e.doAckError==="function",
            conflict:root.autoPhocusWriting || storage.export_storage_to_pc===true ||
                    storage.ptp_mode_enabled===true || storage.format_active===true || storage.remove_active===true ||
                    storage.storage_processing_counter>0,
            storageReady:storage.export_storage_to_pc===false && storage.ptp_mode_enabled===false &&
                    storage.format_active===false && storage.remove_active===false && storage.storage_processing_counter===0,
            busy:rec.busy || ["idle","saved"].indexOf(v.phase)<0 || v.job_kind!=="" ||
                    root.pendingRecordAfterExposure!==null || bodyKeys.startCommandPending ||
                    playbackController.active || videoGallery.visible,
            lent:["connected","remount","preparing","exit_failed","ready"].indexOf(v.usb_wait_reason)>=0,
            liveReceipt:rec.fresh && v.usb_hold===true && v.usb_packet_fresh===true &&
                    v.usb_wait_reason==="none" &&
                    ((v.mode==="photo" && v.session==="down") || (v.mode==="video" && v.session==="up"))
        }
        var result=UsbPolicy.advance(root.usbLatch,event)
        root.usbLatch=result
        if(result.accept && root.isUsbQuestion && e && e.usbConnected===true) {
            e.doAckError()
            root.uiLog("usb_auto_phocus", {mode:v.mode})
        }
    }
