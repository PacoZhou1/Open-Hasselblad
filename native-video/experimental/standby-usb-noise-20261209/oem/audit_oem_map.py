#!/usr/bin/env python3
"""Offline OEM spot-map evidence. Default report contains counts, not factory coordinates."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import struct

FPN_W, FPN_H = 11760, 8842
ACTIVE_W, ACTIVE_H = 11656, 8742
ACTIVE_X, ACTIVE_Y = 52, 96
VIDEO_W, VIDEO_H = 3888, 2912
VIDEO_X, VIDEO_Y = 16, 32
N_BLOCKS = FPN_H // 4
DUMMIES = frozenset(FPN_W * r + x for r in range(4) for x in (16, 20))
CHANNELS = ("R", "G1", "G2", "B")


def decode_col_slice(data, physical):
    if len(data) != 4096 or not (0 <= physical < N_BLOCKS):
        raise ValueError("invalid OEM still block or size")
    start_y = (physical - 1 if physical else N_BLOCKS - 1) * 4 + FPN_H % 4
    words = struct.unpack("<2048H", data)
    at, tiers = 0, []
    for i in range(3):
        if at >= len(words):
            raise ValueError("missing tier")
        end = at + 1 + words[at]
        if end > len(words) or any(v >= FPN_W * 4 for v in words[at + 1:end]):
            raise ValueError("invalid tier span or coordinate")
        coords = ((v % FPN_W, start_y + v // FPN_W) for v in words[at + 1:end] if v not in DUMMIES)
        tiers.append(frozenset(coords))
        at = end
    if any(words[at:]):
        raise ValueError("nonzero trailing OEM block words")
    return tiers


def read_normal(p):
    b = p.read_bytes()
    if len(b) != 8744 or struct.unpack_from("<2I", b) != (7, 2):
        raise ValueError("normal SBPC binary format not pinned")
    n = struct.unpack_from("<I", b, 0x20)[0]
    if n > 1024:
        raise ValueError("invalid normal SBPC count")
    points = set()
    for tier in range(2):
        count, at, _ = struct.unpack_from("<3I", b, 8 + tier * 12)
        if at > n or count > n - at:
            raise ValueError("invalid normal SBPC subtable")
        points.update(struct.unpack_from("<2I", b, 0x24 + 8 * i) for i in range(at, at + count))
    return points


def decode_zoom_prefix(data):
    # Deliberately only an audit of the locally collected bounded prefix,
    # not a truncation-tolerant production calibration parser.
    s = data.decode("ascii", errors="strict")
    key = '"SBPC_CALIB_UNIT_BAD_PIXEL_MAP": ['
    chunks = s.split(key, 2)
    if len(chunks) != 3 or any(t not in chunks[1] for t in (
        '"SBPC_CALIB_UNIT_RAW_HEIGHT": 8742',
        '"SBPC_CALIB_UNIT_RAW_WIDTH": 11656',
        '"SBPC_CALIB_UNIT_SENSOR_MODE": "whiteshot"',
    )):
        raise ValueError("not the audited IMX861 zoom profile header")
    points = re.findall(r"^\s*(\d+)\s*[,\]]", chunks[2].split("]", 1)[0], re.M)
    entries = [int(n) for n in points]
    coords = {}
    for y, x, contrast in zip(entries[::3], entries[1::3], entries[2::3]):
        if not (0 <= x < ACTIVE_W and 0 <= y < ACTIVE_H and 0 <= contrast < 65535):
            raise ValueError("zoom coordinate out of range")
        key = x + ACTIVE_X, y + ACTIVE_Y
        coords[key] = max(coords.get(key, 0), contrast)
    return coords


def project(sx, sy):
    if not (0 <= sx < FPN_W and 0 <= sy < FPN_H) or sy % 3:
        return None
    phase = sx % 2
    x, y = ((sx - 3 * phase) // 6) * 2 + phase - VIDEO_X, sy // 3 - VIDEO_Y
    return (x, y) if 2 <= x < VIDEO_W - 2 and 2 <= y < VIDEO_H - 2 else None


def footprint(x, y, dx=0, dy=0):
    return {(3 * (x + VIDEO_X) + dx + d, 3 * (y + VIDEO_Y) + dy) for d in (0, 2, 4)}


def matches(points, factory, dx=0, dy=0):
    return [fp & factory for fp in (footprint(x,y,dx,dy) for x,y in points)]


def audit(private, clips, holdout):
    tiers = [set(), set(), set()]
    blocks = set()
    for p in sorted(private.glob("col-block-*-spot-tail.bin")):
        n = int(p.name.split("-")[2])
        blocks.add(n)
        for dest, pts in zip(tiers, decode_col_slice(p.read_bytes(), n)):
            dest.update(pts)
    if not blocks:
        raise ValueError("no OEM physical blocks")
    zoom = decode_zoom_prefix((private / "imx861lvbpc_zoom.json.first64k").read_bytes())
    first = next(iter(json.loads(clips.read_text())["per_clip"].values()))
    mapped_by_channel = {}
    all_examples = []
    zoom_x_offsets = Counter()
    for channel, expected in zip(CHANNELS, ((0,0),(1,0),(0,1),(1,1))):
        points = [(x,y) for x,y,_ in first[channel]["examples_xy_and_min_gap"]]
        assert all((x%2,y%2) == expected for x,y in points)
        good = matches(points, zoom.keys())
        mapped_by_channel[channel] = {"samples":len(points), "exact_oem_zoom_matches":sum(map(bool,good))}
        for (x,y), contributors in zip(points,good):
            for sx,sy in contributors:
                if project(sx,sy) != (x,y):
                    raise AssertionError("mapper/projection inconsistency")
                zoom_x_offsets[sx - 3*(x + VIDEO_X)] += 1
        all_examples.extend(points)
    red = [tuple(x["recorded_xy"]) for x in json.loads(holdout.read_text())["red_examples"]]
    good_col = matches(red, tiers[0])
    good_zoom = matches(red, zoom.keys())
    negative_controls = [(2,2), (0,1), (0,2), (0,4), (0,-2),
                         (6,0), (12,0), (-6,0), (48,0), (120,0), (-120,0)]
    projected = [p for sx,sy in tiers[0] if (p:=project(sx,sy)) is not None]
    return {
        "state": "host-audit-only",
        "source": "same physical body, private read-only OEM tables",
        "factory_col_sampled_blocks":len(blocks),
        "factory_col_unique_counts_by_tier":[len(t) for t in tiers],
        "factory_col_sampled_short_tier_mapped_unique":len(set(projected)),
        "factory_zoom_prefix_points":len(zoom),
        "physical_to_recorded": "p=x%2; (2*floor((x-3*p)/6)+p-16, y/3-32); accept y%3=0 only; guard active bounds",
        "zoom_to_full_sensor": "x+52,y+96",
        "within_video_horizontal_photosite_offsets": dict(sorted(zoom_x_offsets.items())),
        "bayer_trials":mapped_by_channel,
        "dark_red_holdout":{"samples":len(red), "exact_col_short":sum(map(bool,good_col)),
            "exact_zoom_prefix":sum(map(bool,good_zoom)),
            "same_physical_coordinate_in_both":sum(bool(a&b) for a,b in zip(good_col,good_zoom))},
        "negative_controls":[{"dx":dx,"dy":dy,"match_count":sum(map(bool,matches(all_examples,zoom.keys(),dx,dy)))}
                             for dx,dy in negative_controls],
        "limits":["the 64 KiB zoom prefix is not exhaustive",
                  "proof is for currently observed MODE21 raster/CFA, not all modes or bodies",
                  "spot coordinates are not random-noise reduction"],
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--private", type=Path, required=True)
    ap.add_argument("--clips", type=Path, required=True)
    ap.add_argument("--holdout", type=Path, required=True)
    ns = ap.parse_args()
    print(json.dumps(audit(ns.private,ns.clips,ns.holdout), indent=2))

if __name__ == "__main__":
    main()
