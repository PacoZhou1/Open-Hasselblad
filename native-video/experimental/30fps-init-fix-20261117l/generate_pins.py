from pathlib import Path
import hashlib,json
from elftools.elf.elffile import ELFFile
H=Path(__file__).resolve().parent;R=H.parents[2]
P=R/'resources/extracted/X2DII_100C_v1_3_16_2(1)_extracted/system/lib64/librcam.so'
assert hashlib.sha256(P.read_bytes()).hexdigest()=='3dd5b37b3db18b3e6b54271e1501b4dd337e101c06cdd386a896b1547b662f66'
rows=[];text=['/* Generated offline from the fixed original librcam; no code patch. */']
with P.open('rb')as f:
 e=ELFFile(f)
 for name,va,n in [('stream_info_getter_pin',0x29d8f8,0x318),('stream_info_outer_pin',0x24fe38,0x90),('hb_readout_cache_pin',0x8ab48,0x10),('pdaf_init_call_pin',0x2ce2e8,0x18)]:
  s=next(s for s in e.iter_sections()if s['sh_type']=='SHT_PROGBITS'and s['sh_addr']<=va and va+n<=s['sh_addr']+s['sh_size']);b=s.data()[va-s['sh_addr']:va-s['sh_addr']+n]
  text.append('static const unsigned char '+name+'['+str(n)+']={'+','.join(hex(x)for x in b)+'};')
  rows.append(dict(name=name,va=hex(va),bytes=n,hex=b.hex()))
(H/'stream_info_pins.h').write_text('\n'.join(text)+'\n')
(H/'pin-source.json').write_text(json.dumps(dict(input=str(P),sha256=hashlib.sha256(P.read_bytes()).hexdigest(),pins=rows),indent=2)+'\n')
