#!/system/bin/sh
dd if=/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_20261117_231026.mov bs=65536 skip=43891 count=1 2>/dev/null | tail -c +47139 | head -c 12226 >/blackbox/x2v-dynamicrows-20261117q-long28/q-mov-moov
chmod 644 /blackbox/x2v-dynamicrows-20261117q-long28/q-mov-moov
