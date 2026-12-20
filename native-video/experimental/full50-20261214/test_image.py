from build import SNAP,FUS,HERE,OUT,one
import subprocess
src=SNAP/'prores-raw-encoder'
oem=HERE.parent/'standby-usb-noise-20261209/oem'
# Fix only a reference scalar expression. Existing NEON uses s+x-two.
reference=one((src/'prr_pre.c').read_text(),'s[x - two]','*(s + x - two)')
(OUT/'reference_pre.c').write_text(reference)
subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O2',
  '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',src,'-I',FUS,
  '-I',oem,oem/'oem_spotmap.c',HERE/'test_image.c',OUT/'reference_pre.c','-o',OUT/'test_image'],check=True)
subprocess.run([OUT/'test_image'],check=True)
nr=OUT/'ticketicsdepnr'
if (nr/'nr_rows.h').exists():
    subprocess.run(['clang','-std=c11','-Wall','-Wextra','-Werror','-O2','-DX2V_FUSED_50_NR=1',
      '-fsanitize=address,undefined','-fno-sanitize-recover=all','-I',src,'-I',FUS,'-I',nr,
      '-I',oem,oem/'oem_spotmap.c',HERE/'test_image.c',OUT/'reference_pre.c','-o',OUT/'test_mix'],check=True)
    subprocess.run([OUT/'test_mix'],check=True)
