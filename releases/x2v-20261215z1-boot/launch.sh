#!/system/bin/sh
set -eu
cd /blackbox/x2v-shutter-20261215z1
sha256sum -c runtime.sha >/dev/null
exec /system/bin/sh /blackbox/x2v-shutter-20261215z1/supervisor.sh
