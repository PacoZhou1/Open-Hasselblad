#!/system/bin/sh
dd if=/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_20261117_230347.mov bs=65536 skip=32987 count=1 2>/dev/null | tail -c +16113 | head -c 9514 >/blackbox/x2v-dynamicrows-20261117q/q-mov-moov
chmod 644 /blackbox/x2v-dynamicrows-20261117q/q-mov-moov
