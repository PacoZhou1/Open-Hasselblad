"""Local reverse test: predict video sites from archived OEM points before inspecting dark frames.

Only aggregate counts are written. Deliberately withhold the examples originally
used for the lookup, and omit missing rows so class repair cannot favour y=0.
"""
from pathlib import Path
import json
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
LOCAL = ROOT / 'local-verification'
DARK = LOCAL / 'video-standby-usb-noise-20261209'
OUT = LOCAL / 'remaining-20261214/weave-sampling'
sys.path.insert(0, str(HERE.parent / 'standby-usb-noise-20261209/oem'))
from audit_oem_map import decode_zoom_prefix

W, H = 3888, 2912
N = 6
MARGIN = 6
V_OFFSETS = (-6, -4, -2, 0, 2, 4, 6)


def positions():
    zoom = decode_zoom_prefix((DARK / 'oem-private/imx861lvbpc_zoom.json.first64k').read_bytes())
    trial = next(iter(json.loads((DARK / 'raw-spike-scan.json').read_text())['per_clip'].values()))
    used = {(x, y) for c in trial.values() for x, y, _ in c['examples_xy_and_min_gap']}
    assert len(used) == 28
    sites = []
    for (sx, sy), contrast in zoom.items():
        p = sx % 2
        x = 2 * ((sx - 3*p)//6) + p - 16
        dx = sx - 3*(x + 16)
        assert dx in (0, 2, 4)
        for dy in V_OFFSETS:
            if (sy - dy) % 3:
                continue
            y = (sy - dy)//3 - 32
            if not (MARGIN <= x < W-MARGIN and MARGIN <= y < H-MARGIN):
                continue
            if y % 6 == 5 or (x, y) in used:
                continue
            sites.append((x, y, dx, dy, contrast))
    return np.array(sites, np.int32), len(zoom)


def measure(fps, sites):
    src = DARK / 'device-dpc/decoded' / f'{fps}-off.first-samples.mov'
    ff = LOCAL / 'false-colour-20261110/decoder/ffmpeg'
    args = [str(ff), '-v', 'error', '-nostdin', '-protocol_whitelist', 'file,pipe',
            '-i', str(src), '-frames:v', str(N), '-pix_fmt', 'bayer_rggb16le',
            '-f', 'rawvideo', '-y', '/dev/fd/1']
    x, y = sites[:, :2].T
    gaps, means = [], []
    with subprocess.Popen(args, stdout=subprocess.PIPE) as handle:
        for i in range(N):
            b = handle.stdout.read(W*H*2)
            if not b:
                break
            frame = np.frombuffer(b, '<u2').reshape(H, W)
            if i < 2:
                continue
            ring = np.stack([frame[y+v, x+u] for v in (-2, 0, 2) for u in (-2, 0, 2) if u or v])
            centre = frame[y,x].astype(np.int32)
            gaps.append(centre - ring.max(axis=0))
            means.append(centre - np.median(ring, axis=0))
        assert handle.wait() == 0 and len(gaps) == N-2
    return np.array(gaps), np.array(means)


def score(sites, gaps, means):
    sig = np.median(means, axis=0)
    low = gaps.min(axis=0)
    # Looking up a low-contrast pixel in a table measured at another time is
    # not a gain calibration. Estimate relative response only. Check both the
    # full list and the subset avoiding the cluster near contrast=61440.
    def relative(cut):
        rng=np.random.default_rng(20261214)
        norm=sig/sites[:,4]
        def mask(d):
            return (sites[:,3]==0)&(sites[:,2]==d)&(sites[:,4]<cut)
        samples=[norm[mask(d)] for d in (0,2,4)]
        med=[np.median(z) for z in samples]
        bs=[np.median(rng.choice(z,size=(5000,len(z))),axis=1) for z in samples]
        ratio=2*bs[1]/(bs[0]+bs[2])
        return dict(n=[len(z) for z in samples], median_signal_over_contrast=np.round(med,6).tolist(),
                    centre_vs_mean_side=round(float(2*med[1]/(med[0]+med[2])),3),
                    bootstrap_p2p5_p97p5=np.round(np.percentile(ratio,[2.5,97.5]),3).tolist())
    def one(mask):
        return dict(n=int(mask.sum()), min_gap_gt_2048=int((low[mask]>2048).sum()),
                    min_gap_gt_512=int((low[mask]>512).sum()),
                    median_above_ring=float(np.median(sig[mask])),
                    p90_above_ring=round(float(np.percentile(sig[mask], 90)), 1))
    return dict(frames=len(gaps), relative_all=relative(65536), relative_below_60000=relative(60000),
                by_dy={str(d):one(sites[:,3] == d) for d in V_OFFSETS},
                by_dx_at_dy0={str(d):one((sites[:,2]==d)&(sites[:,3]==0)) for d in (0,2,4)})


if __name__ == '__main__':
    pts, n = positions()
    report = dict(zoom_points=n, excluded_discovery_sites=28, excluded_y_mod6=5,
                  basis='archived DPC-off; skip first two frames. Gap vs maximum of 8 same-phase neighbours; above_ring vs median. Each dy is an independent hypothesis, not a new sample pool.',
                  clips={})
    for fps in (30, 25, 24):
        vals = measure(fps, pts)
        report['clips'][str(fps)] = info = score(pts, *vals)
        print(fps, info, flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / 'dark-evidence.json').write_text(json.dumps(report, indent=2)+'\n')
