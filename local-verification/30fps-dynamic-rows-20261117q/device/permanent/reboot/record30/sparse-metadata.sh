#!/system/bin/sh
dd if=/mnt/media_rw/ssd/X2V_RAW/X2V_PRR_20261118_001213.mov bs=65536 skip=6942 count=2 2>/dev/null | tail -c +65208 | head -c 3034 >/blackbox/x2v-q-postreboot-20261118/postboot-mov-moov
chmod 644 /blackbox/x2v-q-postreboot-20261118/postboot-mov-moov
