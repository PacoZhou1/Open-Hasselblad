"""Read only static files. Verify the 8K label against the firmware tables."""
from pathlib import Path
import hashlib
import json
import re
import struct
from elftools.elf.elffile import ELFFile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
OUT = ROOT/'local-verification/recovery-20261216/audit-hdr'
LIB = next((ROOT/'resources/extracted').glob('X2DII_100C_v1_3_16_2*/system/lib64'))
EV = ROOT/'research/full-fov-pipeline'
CLOCK = 72000000


def digest(data):
    return hashlib.sha256(data).hexdigest()


def table(path,key):
    with path.open('rb') as f:
        elf = ELFFile(f)
        row, = elf.get_section_by_name('.dynsym').get_symbol_by_name(key)
        f.seek(next(elf.address_offsets(row['st_value'])))
        return f.read(row['st_size'])


def bytes_at(elf,addr,n):
    elf.stream.seek(next(elf.address_offsets(addr)))
    b = elf.stream.read(n)
    assert len(b) == n
    return b


def estimate(w,h):
    # 16-bit rectangular frames, no pitch padding. Only count inputs
    # and illustrative stream slots, not allocator/receiver/ISP overhead.
    frame = w*h*2
    mb = 1<<20
    return dict(width=w,height=h,bytes_per_frame=frame,
                frames_only_gb_s_24=round(frame*24/1e9,5),
                input4_stream3_10mib=round(4*frame/mb+30,3),
                input5_stream5_10mib=round(5*frame/mb+50,3),
                output_slot_10mib_min_raw_compression=round(frame/(10*mb),3),
                wrapper_multiple_of_eight=(w%8==h%8==0))


def run():
    runtime = LIB/'librcam.so'
    sensor = LIB/'libsensor_imx861.so'
    hb = LIB/'camera/plugins/hal/libdcam_cam_info_e2_hb722.so'
    evidence = json.loads((EV/'mode-evidence.json').read_text())
    prior = json.loads((EV/'sensor-mode-crosswalk/librcam-mode52/crosswalk.json').read_text())
    firmware = {x.name:digest(x.read_bytes()) for x in (runtime,sensor,hb)}
    assert firmware[runtime.name] == prior['librcam']['sha256']
    key = 'sensor_imx861_readout_output_info_table'
    raw = table(runtime,key)
    assert raw == table(sensor,key) and len(raw) == 56*168
    assert digest(raw) == prior['readout_table']['sha256']
    modes = []
    for i in range(56):
        row = raw[i*168:i*168+168]
        name = row.split(b'\0',1)[0].decode()
        size = list(struct.unpack_from('<HH',row,0x74))
        transport = list(struct.unpack_from('<HH',row,0x6c))
        x,y = struct.unpack_from('<HH',row,0x94)
        r = evidence['sensor_table']['rows'][i]
        assert i == r['driver_table_index'] and name == r['name']
        assert size == r['active_size'] and transport == r['interface_size_candidate']
        assert [x,y] == [r['xhs_min_candidate'],r['xvs_min_candidate']]
        modes.append(dict(index=i,name=name,size=size,transport=transport,xhs=x,xvs=y,
                          nominal_upper=round(CLOCK/x/y,5)))
    outside = sorted(set(b.decode() for b in re.findall(rb'IMX861_MODE_\w+',runtime.read_bytes()))
                     - {r['name'] for r in modes})
    assert outside == ['IMX861_MODE_INVALID'], outside
    info = table(hb,'imx861bqr_mode')
    assert len(info) == 8*132
    for i,row in enumerate(evidence['hb722_table']['rows']):
        w,h,fps = struct.unpack_from('<III',info,i*132+0x44)
        assert [w,h] == row['geometry_candidate'] and fps == row['fps_scaled_integer_candidate']
    registry = []
    # Mode-info is a different namespace from the HB722 graph's 8 rows.
    with runtime.open('rb') as f:
        elf = ELFFile(f)
        count, = struct.unpack('<I',bytes_at(elf,0x581668,4))
        assert count == 24
        arr = bytes_at(elf,0x47a8f4,count*132)
        for i in range(count):
            row = arr[i*132:i*132+132]
            assert digest(row) == prior['hb_to_driver'][i]['mode_info_sha256']
            name = row.split(b'\0',1)[0].decode()
            driver = row[0x40]
            hz,a = struct.unpack_from('<II',row,0x44)
            b, = struct.unpack_from('<I',row,0x54)
            registry.append(dict(hb_index=i,name=name,driver=driver,timing=[hz,a,b],
                                 ratio=round(hz/a/b,5),crop_flag=row[0x64],
                                 extra_height=struct.unpack_from('<I',row,0x74)[0]))
    tag, = [r for r in registry if '8K' in r['name']]
    source = modes[tag['driver']]
    capable = [r for r in modes if min(r['size'][0],r['transport'][0])>=8192 and
                min(r['size'][1],r['transport'][1])>=4320]
    wide = [r for r in modes if min(r['size'][0],r['transport'][0])>=7680]
    assert len(capable)==14 and len([r for r in wide if min(r['size'][1],r['transport'][1])>=4320])==14
    fastest = min(r['xhs'] for r in wide)
    assert min(r['xhs'] for r in capable)==fastest
    # Even if horizontal transport is not screened, no nominal 4320+-row
    # readout reaches 23.976. A new mode with shorter lines is out of scope.
    assert not any(r['size'][1]>=4320 and r['nominal_upper']>=24000/1001 for r in modes)
    fives = [r['index'] for r in modes if r['nominal_upper']>=24 and
             min(r['size'][0],r['transport'][0])>=5120 and min(r['size'][1],r['transport'][1])>=2880]
    return dict(scope='Static firmware only; no dynamic timings, ROI, encoder capability or camera throughput established.',
        firmware_sha256=firmware,table_sha256=digest(raw),driver_rows=len(modes),hb722_graph_rows=len(info)//132,
        hb_mode_info_rows=len(registry),unlisted_driver_strings=outside,mode_tag=tag,tag_driver=source,
        tag_no_blanking_4320_fps=round(CLOCK/source['xhs']/4320,6),
        geometry_8k=[r['index'] for r in capable],
        best_nominal_fps=max(r['nominal_upper'] for r in capable),
        shortest_wide_xhs=fastest,best_4320_no_blanking_fps=round(CLOCK/fastest/4320,6),
        xhs_max_for_4320_no_blanking={str(f):int(CLOCK/f/4320) for f in (24000/1001,24,25,30)},
        static_5k24_geometry_only=fives,profile_5k24=[r['hb_index'] for r in registry if r['driver'] in fives],
        upper_bounds_exclude_hidden_crop_timing=True,
        pools=[estimate(*s) for s in [(3888,2912),(5120,2880),(7680,4320),(8192,4320),(11760,2946)]])


if __name__=='__main__':
    r = run()
    OUT.mkdir(parents=True,exist_ok=True)
    (OUT/'modes.json').write_text(json.dumps(r,indent=2)+'\n')
    print(json.dumps(r,indent=2))
