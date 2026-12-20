"""Read saved motion sidecars only. Does not operate the camera.

Use python3 -B motion.py /path/STEM.motion.json [more...]
or pass position-status.json from the same PID at successive times.
"""
import json
import math
import statistics
import struct
import sys
from collections import Counter
from pathlib import Path


def records(file, magic, fmt):
    raw = file.read_bytes()
    layout = struct.Struct('<' + fmt)
    if len(raw) < 16 or raw[:8].rstrip(b'\0') != magic or struct.unpack_from('<II', raw, 8) != (layout.size, 1):
        raise ValueError('Invalid binary header: ' + str(file))
    return list(layout.iter_unpack(raw[16:]))


def stats(rows):
    if not rows:
        return None
    if any(not math.isfinite(v) for row in rows for v in row):
        raise ValueError('Nonfinite observation')
    return dict(samples=len(rows), unique=len(set(rows)),
                span=[max(c)-min(c) for c in zip(*rows)],
                deviation=[statistics.pstdev(c) for c in zip(*rows)])


def audit(path):
    meta = json.loads(path.read_text())
    if 'native_response_hex' in meta:
        observed = meta['responses'] > 0 and meta['last_mono_ns'] > 0
        xyz = struct.unpack('<5x3f', bytes.fromhex(meta['native_response_hex'])) if observed else None
        return dict(file=path.name, responses=meta['responses'], ns=meta['last_mono_ns'], xyz=xyz)
    def read(name, magic, fmt):
        return records(path.with_suffix('.'+name), magic, fmt)
    pos = read('displacement', b'X2VPOS2', 'QQQ5x3f3xi')
    if meta.get('ibis_displacement_samples', len(pos)) != len(pos):
        raise ValueError('Displacement count mismatch')
    for p in pos:
        if p[0] < p[2]:
            raise ValueError('Invalid timestamp pair')
    if any(a[0]>=b[0] or a[1]+1!=b[1] for a,b in zip(pos,pos[1:])):
        raise ValueError('Displacement discontinuity')
    mode_counts = Counter(r[-1] for r in pos)
    # Early POS2 samples had a reserved zero word, not a mode.
    mask = meta['ibis_native_mode_mask']
    if set(mode_counts)=={0} and mask!=1:
        mode_counts = None
    summary = dict(file=path.name, requested=meta['ibis_requested'], mask=mask,
                   first=meta['ibis_native_first'], last=meta['ibis_native_last'],
                   observed_active2=meta['ibis_active_observed'], per_position_modes=mode_counts,
                   samples=len(pos), raw_displacement=stats([r[3:6] for r in pos]),
                   units_calibrated=False, benefit_verified=False,
                   overflows={k:v for k,v in meta.items() if k.endswith('overflow')}, error=meta['error'])
    if len(pos)>1:
        summary['position_hz']=(len(pos)-1)*1e9/(pos[-1][0]-pos[0][0])
        latency = [(r[0]-r[2])/1e6 for r in pos if r[2]]
        summary['median_rtt_ms']=statistics.median(latency) if latency else None
    if path.with_suffix('.frames').exists():
        frames = read('frames', b'X2VFRM2', 'QQQQIIII')
        if len(frames)!=meta['written_frames'] or not frames:
            raise ValueError('Frame count mismatch')
        summary['frames']=len(frames)
        summary['native_frame_gaps']=sum((b[5]-a[5]) % (1<<32)!=1 for a,b in zip(frames, frames[1:]))
        lo, hi = (r[1]*1000+meta['receiver_offset_ns'] for r in (frames[0], frames[-1]))
        if path.with_suffix('.imu').exists():
            imu = read('imu', b'X2VIMU4', 'QQQQ6fIi')
            if len(imu)!=meta['samples']:
                raise ValueError('IMU count mismatch')
            summary['body_gyro_raw']=stats([r[4:7] for r in imu if lo<=r[0]<=hi])
        if path.with_suffix('.ibis').exists():
            events=read('ibis', b'X2VIB1', 'QQ6i88s')
            # Ring contains history from earlier clips. Keep only callbacks
            # during this clip; clock alignment is receiver based, not optical.
            summary['mode_callbacks_first_to_last_frame']=[
                [round((r[0]-lo)/1e6,3), r[3]] for r in events if r[2]==0 and lo<=r[0]<=hi]
    return summary


if __name__ == '__main__':
    print(json.dumps([audit(Path(p)) for p in sys.argv[1:]], indent=2, allow_nan=False))
