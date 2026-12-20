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
    // Native Sv codes, not the formatted ISO label. 32766 is a *selection*,
    // never the gain to program. Auto metering can fall between manual stops.
    readonly property int autoSv: 32766
    property int entrySv: -1
    property bool requestedSv: false
    property bool photoSvWritten: false
    property int handbackSv: -1

    function supported(sv) {
        if (!vm || !vm.svList || !Number.isInteger(sv)) return false
        for (var i=0; i<vm.svList.length; ++i)
            if (vm.svList[i] === sv) return true
        return false
    }
    function manualSv(sv) {
        return Number.isInteger(sv) && sv > 0 && sv < autoSv
    }
    function nearestManual(current) {
        if (!manualSv(current) || !vm.svList) return -1
        var chosen = -1, gap = Infinity
        for (var i=0; i<vm.svList.length; ++i) {
            var sv = vm.svList[i]
            if (!manualSv(sv)) continue
            var distance = Math.abs(current - sv)
            if (distance < gap || (distance === gap && sv < chosen)) {
                chosen = sv
                gap = distance
            }
        }
        return chosen
    }
    function isoConfirmed(sv) {
        if (!vm || vm.svSelected !== sv) return false
        if (sv === autoSv) return vm.isAutoIso === true
        return manualSv(sv) && vm.isAutoIso === false && vm.videoCurrentSv === sv
    }
    function targetSv() {
        if (!vm) return -1
        if (photo && manualSv(photo.sv)) return photo.sv
        if (vm.svSelected === autoSv && vm.isAutoIso)
            return nearestManual(vm.videoCurrentSv)
        if (manualSv(vm.svSelected) && !vm.isAutoIso) return vm.svSelected
        return -1
    }
    // This runs inside the native mode-change timer: AF and the first
    // shutter stay parked until both acknowledgements, with one deadline.
    function lockIso() {
        if (entrySv < 0) {
            var target = targetSv()
            if (!manualSv(target) || !supported(target)) return "wait"
            entrySv = target
        }
        if (isoConfirmed(entrySv)) return "done"
        if (!requestedSv && vm.svSelected !== entrySv && supported(entrySv)) {
            requestedSv = true
            vm.setSvSelected(entrySv)
            note("iso_requested")
        }
        return "wait"
    }
    function snapshot() {
        if (!vm || vm.settingsMode === HblmTypes.E_SettingsMode_Max) return null
        var sv = vm.svSelected
        if (sv !== autoSv && !manualSv(sv)) return null
        if (vm.isFullAuto) return {fullAuto:true, mode:vm.settingsMode, sv:sv}
        var mode = vm.expMode
        if ([HblmTypes.E_ExpMode_Manual, HblmTypes.E_ExpMode_AperturePriority,
             HblmTypes.E_ExpMode_ShutterSpeedPriority, HblmTypes.E_ExpMode_ProgramNormal].indexOf(mode) < 0) return null
        return {fullAuto:false, mode:mode, sv:sv}
    }
    function remember() {
        if (inVideo || !sawPhoto) return
        var current = snapshot()
        if (current && (!sameMode(photo, current) || photo.sv !== current.sv)) photo = current
    }
    function sameMode(a, b) {
        return !!a && !!b && a.mode === b.mode && a.fullAuto === b.fullAuto
    }
    function allowed(pid) {
        return inVideo && !leaving && !blocked && pid > 0 && pid === sourcePid &&
               vm && preferences.manualOnEntry
    }
    function acknowledge(result, pid) {
        if (ownerPid !== pid) return
        ownerPid = 0
        if (result === "done" && vm && !vm.isFullAuto && vm.expMode === HblmTypes.E_ExpMode_Manual &&
                isoConfirmed(entrySv)) {
            note("manual_confirmed")
        } else note("manual_" + result)
    }
    function photoBusy() {
        return !vm || vm.videoAfNavigation || vm.inSession || vm.exposing ||
               vm.videoExposureChangePending || blocked
    }
    function endVisit(now) {
        var original = photo
        var handBack = restore
        photo = null
        ownerPid = 0
        inVideo = pending = restore = false
        expires = 0
        if (!handBack || !original) return
        var current = snapshot()
        if (!current || photoBusy()) { note("photo_busy"); return }
        if (sameMode(current, original) && isoConfirmed(original.sv)) {
            note("photo_unchanged")
            return
        }
        // Restore the mode first: the OEM can change ISO itself on a mode
        // transition. Never write a second time against a moving readback.
        if (!sameMode(current, original)) {
            if (original.fullAuto) {
                if (!(vm.settingsModeList & (1 << original.mode))) { note("photo_unavailable"); return }
                vm.setSettingsMode(original.mode)
            } else {
                if (!(vm.expModeList & (1 << original.mode))) { note("photo_unavailable"); return }
                vm.setExpMode(original.mode)
            }
        }
        photoExpected = original
        photoDeadline = now + 2500
        photoSvWritten = false
        handbackSv = current.sv
        note("photo_requested")
    }
    function finishPhoto(now) {
        var original = photoExpected
        if (!original) return
        if (now >= photoDeadline || photoBusy()) {
            photoExpected = null
            note("photo_unconfirmed")
            return
        }
        if (!sameMode(snapshot(),original)) return
        if (isoConfirmed(original.sv)) {
            photoExpected = null
            note("photo_confirmed")
            return
        }
        if (photoSvWritten || vm.svSelected === original.sv || original.fullAuto) return
        // A fresh selection by the photographer takes priority over this restore.
        if (vm.svSelected !== handbackSv) {
            photoExpected = null
            note("photo_iso_changed")
            return
        }
        if (supported(original.sv)) {
            photoSvWritten = true
            vm.setSvSelected(original.sv)
            note("photo_iso_requested")
        }
    }
    function observe(s, fresh, now) {
        if (!fresh || !s || s.schema !== 1 || s.fresh !== true) return
        if (s.mode === "photo") {
            if (Gate.photoStable(s) && s.boot_pending !== 1 && !s.usb_hold) {
                if (s.phase === "error") { restore = false; photoExpected = null }
                if (inVideo) endVisit(now)
                finishPhoto(now)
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
            entrySv = -1
            requestedSv = false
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
        var alreadyM = !!snapshot() && !vm.isFullAuto && vm.expMode === manual
        if (alreadyM && isoConfirmed(targetSv()) && vm.svSelected !== autoSv) {
            restore = !!photo
            entrySv = vm.svSelected
            note("already_manual")
            return
        }
        var pid = sourcePid
        ownerPid = pid
        vm.queueVideoExposure("mode", manual)
        vm.videoExposureCommand.applied = alreadyM
        vm.videoExposureCommand.entryIsoStep = function() { return visit.lockIso() }
        // A mode write can be acknowledged before an ISO timeout or cancellation.
        // Keep the original photo tuple for a normal handback in that case too.
        restore = !!photo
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
