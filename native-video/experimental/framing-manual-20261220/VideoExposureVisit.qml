import QtQuick
import com.hasselblad.types
import "ModeTransitionGate.js" as Gate

// One visit spans profile changes, a sleep/wake cycle and temporary loss of
// the video service. Only a completed photo handback ends it.
QtObject {
    id: visit
    objectName: "x2vVideoExposureVisit"
    required property var preferences
    required property var vm
    required property bool leaving
    required property bool blocked
    required property int sourcePid
    property var photo: null
    property bool sawPhoto: false
    property bool inVideo: false
    property bool pending: false
    property bool restore: false
    property int ownerPid: 0
    property double expires: 0
    property string event: "idle"
    property var photoExpected: null
    property double photoDeadline: 0
    signal action(string reason)

    function note(reason) {
        event = reason
        action(reason)
    }
    function snapshot() {
        if (!vm || vm.settingsMode === HblmTypes.E_SettingsMode_Max) return null
        if (vm.isFullAuto) return {fullAuto:true, mode:vm.settingsMode}
        var mode = vm.expMode
        if ([HblmTypes.E_ExpMode_Manual, HblmTypes.E_ExpMode_AperturePriority,
             HblmTypes.E_ExpMode_ShutterSpeedPriority, HblmTypes.E_ExpMode_ProgramNormal].indexOf(mode) < 0) return null
        return {fullAuto:false, mode:mode}
    }
    function remember() {
        if (inVideo || !sawPhoto) return
        var current = snapshot()
        if (current && !same(photo, current)) photo = current
    }
    function same(a, b) {
        return !!a && !!b && a.mode === b.mode && a.fullAuto === b.fullAuto
    }
    function allowed(pid) {
        return inVideo && !leaving && !blocked && pid > 0 && pid === sourcePid &&
               vm && preferences.manualOnEntry
    }
    function acknowledge(result, pid) {
        if (ownerPid !== pid) return
        ownerPid = 0
        if (result === "done" && vm && !vm.isFullAuto && vm.expMode === HblmTypes.E_ExpMode_Manual) {
            restore = !!photo
            note("manual_confirmed")
        } else note("manual_" + result)
    }
    function endVisit() {
        var original = photo
        var handBack = restore
        photo = null
        ownerPid = 0
        inVideo = pending = restore = false
        expires = 0
        if (!handBack || !original) return
        if (same(snapshot(), original)) { note("photo_unchanged"); return }
        // No retry on a later photo or when the photographer is already shooting.
        if (!snapshot() || vm.videoAfNavigation || vm.inSession || vm.exposing ||
                vm.videoExposureChangePending || blocked) { note("photo_busy"); return }
        if (original.fullAuto) {
            if (!(vm.settingsModeList & (1 << original.mode))) { note("photo_unavailable"); return }
            vm.setSettingsMode(original.mode)
        } else {
            if (!(vm.expModeList & (1 << original.mode))) { note("photo_unavailable"); return }
            vm.setExpMode(original.mode)
        }
        photoExpected = original
        photoDeadline = Date.now() + 2500
        note("photo_requested")
    }
    function observe(s, fresh, now) {
        if (!fresh || !s || s.schema !== 1 || s.fresh !== true) return
        if (s.mode === "photo") {
            if (Gate.photoStable(s) && s.boot_pending !== 1 && !s.usb_hold) {
                if (s.phase === "error") restore = false
                if (inVideo) endVisit()
                if (photoExpected && (same(snapshot(), photoExpected) || now >= photoDeadline)) {
                    note(same(snapshot(), photoExpected) ? "photo_confirmed" : "photo_unconfirmed")
                    photoExpected = null
                }
                sawPhoto = true
                remember()
            }
            return
        }
        if (s.mode !== "video") return
        if (photoExpected) photoExpected = null
        if (!inVideo) {
            // Don't reselect M when the GUI alone restarts over a running session.
            pending = sawPhoto || s.boot_pending === 1 || s.job_kind === "enter" || s.phase === "entering"
            if (!sawPhoto) photo = null
            inVideo = true
            sawPhoto = false
        }
        if (!pending || leaving) return
        if (s.phase === "recording" || s.phase === "starting" || s.phase === "finalizing") {
            pending = false
            note("already_recording")
            return
        }
        if (s.session !== "up" || !s.backend_ready || s.job_kind || s.usb_hold ||
                !(s.source_pid > 0) || s.source_pid !== sourcePid || !(s.raw_total > 0) ||
                (s.phase !== "idle" && s.phase !== "saved")) return
        if (!expires) expires = now + 2500
        if (now >= expires) { pending = false; note("entry_timeout"); return }
        if (!preferences.ready || preferences.saving) return
        if (!preferences.manualOnEntry) { pending = false; return }
        if (!vm || blocked) return
        if (vm.videoExposureChangePending) { pending = false; note("user_change"); return }
        var manual = HblmTypes.E_ExpMode_Manual
        pending = false
        if (snapshot() && !vm.isFullAuto && vm.expMode === manual) {
            restore = !!photo
            note("already_manual")
            return
        }
        var pid = sourcePid
        ownerPid = pid
        vm.queueVideoExposure("mode", manual)
        vm.videoExposureCommand.entryReady = function() {
            return visit.vm.videoAfNavigation && visit.snapshot() !== null &&
                   !!(visit.vm.expModeList & (1 << manual))
        }
        vm.videoExposureCommand.entryAllowed = function() { return visit.allowed(pid) }
        vm.videoExposureCommand.entryPid = pid
        vm.videoExposureCommand.entryFinished = function(result) { visit.acknowledge(result, pid) }
        note("manual_requested")
    }
}
