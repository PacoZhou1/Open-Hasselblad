    property var usbLatch: ({begin:0,done:false,accept:false})
    property string usbTicket: ""
    property string usbLastReason: ""
    readonly property var usbError: FocusProxy.ErrorControl.current_error || ({})
    readonly property bool isUsbQuestion: usbError.CODE === HblmTypes.E_ErrorCode_UsbConnected
    readonly property string usbQuestionId: isUsbQuestion ? String(usbError.UID) : ""
    onUsbQuestionIdChanged: {
        usbTicket=""
        usbLastReason=""
        usbLatch=({begin:0,done:!!(isUsbQuestion && ((rec && rec.busy) ||
                     (playbackController && playbackController.active))),accept:false})
    }
    function usbTrace(reason,v) {
        if (reason===usbLastReason) return
        usbLastReason=reason
        var st=FocusProxy.Storage
        var vm=root.mainModel()
        root.uiLog("usb_decision",{cause:reason,uid:usbQuestionId,state:root.stockState(),
                   action:usbError.ACTION,model:!!(vm && vm.error && vm.error.usbConnected),
                   storage:[st.export_storage_to_pc,st.ptp_mode_enabled,st.storage_processing_counter,
                            st.format_active,st.remove_active],mode:v.mode,ticket:usbTicket,receipt:v.usb_confirm})
    }
