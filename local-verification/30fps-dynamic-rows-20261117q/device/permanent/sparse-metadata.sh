#!/system/bin/sh
dd if=/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_20261117_234105.mov bs=65536 skip=8244 count=1 2>/dev/null | tail -c +46900 | head -c 3382 >/blackbox/x2v-q-install-verification-20261117/rate30-mov-moov
chmod 644 /blackbox/x2v-q-install-verification-20261117/rate30-mov-moov
