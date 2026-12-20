    function checkPhocus(v){
        if (!root.isUsbQuestion || root.usbLatch.done) return
        var storage=FocusProxy.Storage
        var visible=root.stockState()==="usb_connected" && usbError.ACTION===1 &&
                    Number.isInteger(usbError.UID) && usbError.UID>=0
        var modeReady=(v.mode==="photo" && v.session==="down" && v.photo_ready===true && v.source_pid===0) ||
                      (v.mode==="video" && v.session==="up" && v.source_pid>1)
        var conflict=root.autoPhocusWriting || storage.export_storage_to_pc===true ||
                     storage.ptp_mode_enabled===true || storage.format_active===true ||
                     storage.remove_active===true || storage.storage_processing_counter>0 ||
                     (usbTicket!=="" && v.usb_busy_id===usbTicket)
        var busy=rec.busy || ["idle","saved"].indexOf(v.phase)<0 || v.job_kind!=="" ||
                 root.pendingRecordAfterExposure!==null || bodyKeys.startCommandPending ||
                 playbackController.active || videoGallery.visible
        var lent=["connected","remount","preparing","exit_failed","ready"].indexOf(v.usb_wait_reason)>=0
        // Give the native screen time to load during boot. Do not start
        // a new wait window after a busy, disabled or conflicting prompt.
        if (!busy && !conflict && !lent && !root.usbLatch.begin && !visible) {
            root.usbTrace("waiting_view",v)
            return
        }
        var now=Date.now()
        var confirmed=usbTicket!=="" && v.usb_confirm===usbTicket
        var live=rec.fresh && modeReady && v.usb_hold===true && v.usb_packet_fresh===true &&
                 v.usb_wait_reason==="none"
        var event={connected:true,now:now,known:autoPhocusRead,enabled:autoPhocus,
                   visible:visible,busy:busy,lent:lent,conflict:conflict,storageReady:confirmed,liveReceipt:live}
        root.usbLatch=UsbPolicy.advance(root.usbLatch,event)
        if (root.usbLatch.done && !root.usbLatch.accept) {
            root.usbTrace(busy?"busy":lent?"lent":conflict?"conflict":!autoPhocus?"disabled":"expired",v)
            return
        }
        if (root.usbLatch.accept && root.isUsbQuestion && visible) {
            var ticket=usbTicket
            // Same action as the second button in the stock USB dialog.
            FocusProxy.ErrorControl.doAck()
            root.uiLog("usb_auto_phocus",{mode:v.mode,ticket:ticket})
            return
        }
        if (!usbTicket && visible && rec.fresh && modeReady && autoPhocusRead && autoPhocus) {
            var nonce=String(now)
            if(FileRequests.write("usb-choice","file:///tmp/x2v-product/phocus.request",nonce+"\n"))
                usbTicket=nonce
        }
        root.usbTrace(!rec.fresh?"stale":!modeReady?"mode":!autoPhocusRead?"preference":
                      !usbTicket?"unsent":!confirmed?"pending":"checking",v)
    }
