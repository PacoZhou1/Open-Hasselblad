# p: scoped callback priority experiment

Based on frozen n, retaining l initialization fix, fused histogram and m's
2ms input-slot wait. Only resident.o is rebuilt; 33 original objects remain.
No owned-copy path, image-math change, pool growth or new thread.

```
.venv/bin/python native-video/experimental/30fps-callback-priority-20261117p/build.py
```

Only evidence_prepare_native surrounds prepare_native with a temporary nice
scope. Linux raw SYS_getpriority results must be 1..40; nice=20−raw. An original
nice ≤−8 is preserved. Otherwise setpriority(PRIO_PROCESS,current_tid,−8) is
attempted. All prepare return paths run the common scope exit before on_raw
returns to the original vendor callback. Entry and prepare errno are preserved.

Exit first reads priority again. Only a still−8 value is restored to the old
nice. An external change is a conflict and is not overwritten. Read/restore
failure is explicit; **restore_failed or conflicts >0 invalidates experimental
PASS**. Restored means setpriority returned success; priority cannot be made
atomic against arbitrary external changes. No SCHED_FIFO/RR or native query.

Constructor reads X2V_PRR_PRIORITY_BOOST once: default on, exact value 0 disables
boost while retaining identical part probes. The off path still records the
original nice. Each of the existing pool workers attempts its original −8
once, recording set result and raw priority readback without printing.

The original frame-evidence.jsonl schema/fields remain. Its synchronous prepare
duration naturally includes the new priority-scope overhead. The new fixed
`/tmp/x2v-live/priority-evidence.jsonl` is saved only after recording stops and
RAW callbacks drain (temp→successful fclose→rename). A separate stop log
`X2V_PRIORITY_EVIDENCE saved rc=0` confirms export. Failure may leave an older
file; validate PID/clip, used rows, commit=1 and overflow=0 before interpretation.

New sidecar records at most 1024 prepare attempts, 88B each in memory. Match
native_id/source_us/callback_index to n frame trace. No prepare attempt means
no priority record (e.g. invalid shape/no source slot). Header reports read/
apply/skip/restore/failure/conflict/off counters; original_nice_counts indices
0..39 map to nice −20..19. Pool readback reports parts1..3 once per process.

Each record includes original nice and errno results, common dispatch_ns,
four part_start_us offsets from dispatch, four part_us wall durations and
owner_wait_us after part0 ends (mutex reacquisition + pending completion).
Part end relative to dispatch is start offset + duration. Each worker writes
only its own timing cells; owner copies after pool join while fused_mu remains
held, so a later frame cannot overwrite them. Durations are wall time,
including scheduling/preemption, not CPU time. UINT32_MAX means unavailable.
Flags: readOK1, applied2, alreadyHigh4, restored8, timingValid16,
restoreFailed32, externalConflict64, disabled128. No recording I/O or pointer
retention is added.

Four ASAN/UBSAN host groups exercise the actual scope/timing/export helpers
with OS stubs: raw boundaries/success/skip, errors/conflict/off with errno
preservation, pool readback and time format, bounded1024+overflow17. They do
not establish on-device scheduling gains. ABI imports, versions, exports and
DT_NEEDED are unchanged relative to n. Rollback restores n's DSO.
