"""Read immutable local firmware tables, the archived topology list and G50 view descriptor."""
import json
import re
import struct
import sys

from exposure import HERE, ROOT, R
sys.path.insert(0,str(HERE.parents[1]/'audit-hdr'))
from inspect_modes import ELFFile, LIB, EV, bytes_at, digest, table


def scan():
    lib=LIB/'librcam.so'
    key='sensor_imx861_readout_output_info_table'
    raw=table(lib,key)
    assert len(raw)==56*168 and raw==table(LIB/'libsensor_imx861.so',key)
    index=[17,18,20]
    entries=[]
    for i,code in zip(index,'CDG'):
        row=raw[i*168:(i+1)*168]
        name=row.split(b'\0',1)[0].decode()
        assert name=='IMX861_MODE_21_'+code
        entries.append(dict(driver=i,name=name,unknown_format_word=hex(struct.unpack_from('<I',row,0x5c)[0]),
            interface=struct.unpack_from('<HH',row,0x6c),active_candidate=struct.unpack_from('<HH',row,0x74)))
    with lib.open('rb') as f:
        elf=ELFFile(f)
        n,=struct.unpack('<I',bytes_at(elf,0x581668,4))
        assert n==24
        reg=bytes_at(elf,0x47a8f4,132*n)
    names=[r.split(b'\0',1)[0].decode() for r in [reg[i*132:(i+1)*132] for i in range(n)]]
    drivers=list(reg[64::132])
    topo=EV/'raw-banding-calibration-investigation/native-sub-sbin-profile-audit/sbin-profile-evidence.json'
    mapall=json.loads(topo.read_text())['topology_mode_map']
    hdr=[r for r in mapall if 'HDR' in r['topology']]
    conf=(R/'receivers/50-budget/view.conf').read_text()
    sections=dict(re.findall(r'^\[normal_liveview_raw_calib:([^]]+)\]([\s\S]*?)(?=^\[|\Z)',conf,re.M))
    ports=[k for k,v in sections.items() if 'DUSS_PIXFMT_RAW' in v]
    assert ports==['liveview_raw']
    fields=dict(re.findall(r'^[ \t]*(\w+)\s*=\s*(\S+)',sections[ports[0]],re.M))
    dyn=LIB/'libaaa.so'
    with dyn.open('rb') as f:
        elf=ELFFile(f)
        cg={}
        for name in ['ae_sensor_get_cg_info_imx861','ae_sensor_update_static_info_imx861']:
            symbol,=elf.get_section_by_name('.dynsym').get_symbol_by_name(name)
            cg[name]=[hex(symbol['st_value']),symbol['st_size']]
        section,=[s for s in elf.iter_sections() if s['sh_addr']<=0x790ec0<s['sh_addr']+s['sh_size']]
        assert section['sh_type']=='SHT_NOBITS'
        cg['referenced_table_0x790ec0']=section.name
    return dict(scope='Offline tables only. No live readout parameters inferred; absence of a label is not proof of hardware limits.',
        firmware=str(LIB.relative_to(ROOT)),table_sha256=digest(raw),modes=entries,
        registry_rows=n,registry_cdg=[i for i,v in enumerate(drivers) if v in index],
        registry_named_hdr=[k for k in names if 'HDR' in k.upper()],
        topology_count=len(mapall),topologies_named_hdr=hdr,
        g50_raw_streams=ports,g50_raw=fields,cg_symbols=cg,aaa_sha256=digest(dyn.read_bytes()))


if __name__=='__main__':
    print(json.dumps(scan(),indent=2))
