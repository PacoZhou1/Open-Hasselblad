#!/system/bin/sh
set -eu
cd /blackbox/x2v-shutter-20261214h
sha256sum -c runtime.sha >/dev/null
exec /system/bin/sh /blackbox/x2v-shutter-20261214h/supervisor.sh
