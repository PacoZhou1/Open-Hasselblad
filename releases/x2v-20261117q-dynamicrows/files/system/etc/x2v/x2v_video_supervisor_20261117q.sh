#!/system/bin/sh
# The 17b boot has waited for /blackbox and restored the preference ledger.
# Refuse to replace the stock GUI if either tested script is missing or changed.
set -eu
Q=/blackbox/x2v-dynamicrows-20261117q
printf '%s  %s\n' 61871ce9d8b32bbd7f088491f3d1b107e8e5299a00ed55b37d2580333682493f "$Q/session_q.sh" | sha256sum -c - >/dev/null 2>&1
printf '%s  %s\n' 5bedb4ccff1cb68f3b98eac3799bf24cdfc97d00963668e894b718369e52adac "$Q/supervisor_q.sh" | sha256sum -c - >/dev/null 2>&1
exec /system/bin/sh "$Q/supervisor_q.sh"
