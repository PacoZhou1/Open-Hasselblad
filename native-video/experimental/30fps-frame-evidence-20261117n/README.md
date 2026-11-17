# n: bounded 30fps PRR frame evidence

Diagnostic candidate only. Based on frozen m; only resident is rebuilt. l's
owned stream-info callback, m's slot wait, and 17i fused histogram remain.
No camera operations were performed.

Build from workspace root:

```
.venv/bin/python native-video/experimental/30fps-frame-evidence-20261117n/build.py
```

Output/receipt: `libx2v_vot30_frameevidence_20261117n.so` and
`candidate-receipt.json`. Three ASAN/UBSAN host test groups check concurrent
unique reservation (1024 callbacks), wrapped native IDs, and bounded overflow
with canaries. The boundary group also exports partial/uncommitted evidence.
No new imports, exports, or DT_NEEDED relative to m; 33 link objects reused.

PRR recording callbacks reserve unique slots in a static 1024×48B array;
total storage 49168B (plus two clip boundary timestamps). No allocation,
locks, SDK queries, image sampling or I/O are added to the producer. Capacity
exhaustion increments overflow and never overwrites an old entry. The same
source/in-flight lifecycle contract is inherited; no new concurrency safety
claim is made for the vendor or existing bucket counters.

After recording is cleared and RAW callbacks drain, export goes to
`/tmp/x2v-live/frame-evidence.jsonl.tmp`; successful writes and fclose precede
rename to `/tmp/x2v-live/frame-evidence.jsonl`. This is the fixed live path,
not an automatically published MOV sidecar. Copy it before another take.
Failure is logged once as `X2V_FRAME_EVIDENCE saved rc=-1`; it does not change
the recording's error/result. A previous complete file may remain on failure.

The first JSONL line carries PID, clip generation, fps, original clip_begin,
recording_enable_before_ns and recording_disable_after_ns (snapshots adjacent
to the two stores, not exact hardware boundaries), capacity, reserved, used,
committed, overflow and coverage_partial. Before analysis, require save rc=0,
matching current PID/clip/begin, and exactly `used` following records; count
commit=1 records and match `committed`. Do not use a stale or truncated file.

Each committed event contains native_id, source_us (µs), arrival_mono_ns,
own_end_mono_ns, callback_index, prepare_elapsed_us, prepare_rc, flags, commit.
The mono arrival reuses the existing motion clock. End is immediately before
our on_raw returns; it excludes the vendor original callback which follows.
Prepare duration covers prepare_native only, including its slot wait. When
prepare did not run, elapsed=4294967295 and rc=-2147483648 are sentinels, not
successful zero values. If clock measurement is invalid, elapsed also retains
the sentinel even though PREPARED is set.

Flags: bit0 shape valid, bit1 another owned callback was in flight at entry,
bit2 prepare ran, bit3 metadata unavailable. Invalid shape does not cause new
source/ID reads; it records native_id=0/source_us=0, and bit3 is the
authority (a valid native ID can naturally equal UINT32_MAX).
Bits8+ outcome: 1 invalid shape, 2 no source slot,
3 prepare failed, 4 successful enqueue. Per-event EAGAIN alone does not tell
stage1 (fused mutex) from stage2 (input slot); do not attach the global first
failure stage to every event.

Reservation order is not strict arrival or sensor order. Compare entry mono,
native ID (allow uint32 wrap), and source_us together; explicitly identify
overlap/reordering and non-forward timestamps. A middle source-time gap alone
is not automatically a missing sensor exposure. Continuous source with a
prepare failure identifies an owned drop; continuous source with irregular
arrival suggests buffering/scheduling. A source/ID hole surviving ordering
checks locates missing delivery before prepare, without distinguishing
Sensor/ISP/driver. Report its position relative to the recorded start/stop
snapshots; no fixed head/tail exemption is assumed. Overflow or missing commit
means partial coverage, never proof that the uncovered tail has no gaps.

Rollback: restore m's resident DSO; no source/config/protocol migration.
