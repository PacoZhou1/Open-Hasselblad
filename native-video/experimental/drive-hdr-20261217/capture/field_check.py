"""Rebuild 30p field evidence from take folders. This never writes approval files."""
import json
import struct
import sys
from pathlib import Path

from review_take import evaluate, require
from continuity import chunk, movie


def read(path):
    return json.loads(path.read_text())


def window_bytes(directory):
    """Largest moving sample total, not a measured stall or sustained write rate."""
    meta = read(directory / 'meta.json')
    n = meta['frames']
    tail = (directory / 'tail').read_bytes()
    length = movie(tail, int((directory / 'size').read_text()), n, 30, meta['bytes'])
    box = tail[-length + 8:]
    for atom in (b'trak', b'mdia', b'minf', b'stbl'):
        box = chunk(box, atom)
    offsets = [0]
    for (size,) in struct.iter_unpack('>I', chunk(box, b'stsz')[12:]):
        offsets.append(offsets[-1] + size)
    require(len(offsets) == n + 1 and n >= 20, 'short size table')
    # 619 ms spans 18.57 intervals; include one more frame and the part of a
    # non-aligned write that can be left over. Existing queue debt is separate.
    return {str(k): 4095 + max(b-a for a, b in zip(offsets, offsets[k:])) for k in (19, 20)}


def field(root, names):
    report = evaluate([root / name for name in names])
    samples = set()
    contexts = set()
    for name, take in zip(names, report['takes']):
        directory = root / name
        frames = (directory / 'frames.jsonl').read_text().splitlines()
        h = json.loads(frames[0])
        record = (h['pid'], h['clip'], h['clip_begin_mono_ns'])
        require(record not in samples, 'same recording submitted twice')
        samples.add(record)
        contexts.add(h['pid'])
        before = directory / 'before.json'
        if before.exists():
            require(read(before)['source_pid'] == h['pid'], 'preflight process mismatch')
            require(read(directory / 'after.json')['source_pid'] == h['pid'], 'recorder changed')
        take['folder'] = name
        take['window_bytes_with_alignment'] = window_bytes(directory)
        take['source_pid'] = h['pid']
        take['decoded_samples'] = []
        proof = directory / 'verify-bytes.json'
        if proof.exists():
            decoded = read(proof)
            indices = decoded['indices']
            require(decoded['clip'] == take['clip'] and 0 < len(indices) == len(set(decoded['decoded'])),
                    'stale or incomplete decode')
            require(indices == sorted(set(indices)) and indices[0] >= 0 and indices[-1] < take['frames'],
                    'decode outside clip')
            take['decoded_samples'] = indices
    report['source_sessions'] = len(contexts)
    report['whole_source_frames'] = sum(t['source_span'] for t in report['takes'])
    report['max_write_ms'] = max(t['slow_write_ms'] for t in report['takes'])
    report['max_start_us'] = max(t['first_two_seconds_peak_us'] for t in report['takes'])
    report['decoder_sample_count'] = sum(len(t['decoded_samples']) for t in report['takes'])
    return report


if __name__ == '__main__':
    result = field(Path(sys.argv[1]), sys.argv[2:])
    print(json.dumps(result, indent=2))
    if result['flagged']:
        raise SystemExit(1)
