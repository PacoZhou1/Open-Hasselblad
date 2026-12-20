# A process number and a start tick can both repeat at every power-on.
# Serialize claiming the handoff, never unlink or signal its previous owner.
# mksh closes descriptors from "exec 9>>" across exec; explicitly duplicate
# it for toybox and close it before launching the GUI or any helper.
exec 9>>"$RUN/supervisor.claim" || exit 1
toybox flock -n 8 8>&9 || exit 0
boot_id=
IFS= read -r boot_id </proc/sys/kernel/random/boot_id || exit 1
[ -n "$boot_id" ] || exit 1
mkdir -p "$LOCK" || exit 1
old_boot= op= os=
if [ -r "$LOCK/boot" ];then IFS= read -r old_boot <"$LOCK/boot" || :;fi
if [ -r "$LOCK/owner" ];then read -r op os <"$LOCK/owner" || :;fi
if [ -z "$old_boot" ] || [ "$old_boot" = "$boot_id" ];then
    if [ "$op" != "$$" ] && alive "$op" "$os";then
        # A legacy owner has no boot id. Check the actual script too, not
        # just the interpreter; only an X2V supervisor is a duplicate.
        prior_cmd=$(tr '\000' ' ' <"/proc/$op/cmdline" 2>/dev/null) || prior_cmd=
        case "$prior_cmd" in
            */blackbox/x2v-shutter-*/supervisor.sh*|*/system/etc/x2v/x2v_video_supervisor_*.sh*) exit 0;;
        esac
    fi
fi
pstart $$ || exit 1
printf '%s %s\n' "$$" "$PS" >"$LOCK/owner.new" && mv "$LOCK/owner.new" "$LOCK/owner" || exit 1
printf '%s\n' "$boot_id" >"$LOCK/boot.new" && mv "$LOCK/boot.new" "$LOCK/boot" || exit 1
exec 9>&-
