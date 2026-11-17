# q: dynamic 32-row scheduling

Based on frozen p. Only the row assignment changes: four existing executors
claim disjoint [first,last) chunks with relaxed atomic fetch_add(next_row,32).
The 2912-row frame has exactly 91 chunks. No new thread or image buffer;
black, fused pixel/histogram operations, encoder and graph objects are reused.
p priority scope, l init fix, histogram ON and m input wait remain.

```
.venv/bin/python native-video/experimental/30fps-dynamic-rows-20261117q/build.py
```

Under the existing dispatch mutex, reset next_row and each executor's counts
before incrementing generation/broadcast. All three pool workers still join
the current generation and decrement pending, even when they claim zero
chunks. Source remains borrowed only through the callback; packet publication
and native unmap still occur after every worker completes. Each destination
row and its global histogram values/mark bytes have one owner. Neighbor rows
remain source-only reads; optical black/OB packet sampling finish before pool
dispatch. Failed range claims write no output and are not counted as chunks.

The existing priority sidecar path remains
`/tmp/x2v-live/priority-evidence.jsonl`: header schema2,
row_schedule=`atomic_chunks_32`; each record adds `part_rows[4]` and
`part_chunks[4]`. For a completed preprocess require sums 2912 and 91.
Timing now measures each executor's entire dynamic loop, not a fixed image
quarter. Start offsets/wall durations and ownerwait remain wall, not CPU time.
Record size120B, capacity1024; n frame trace schema/semantics are unchanged.
Priority failure/conflict and evidence freshness rules remain those of p.

Host tests directly use the production row helper with main +3 pthreads,
asserting each of2912 rows visited once and91 successful chunk claims. A
deliberately late worker gets zero chunks but must still finish before owner
returns. Compare fixed four-way partition against dynamic ranges using the
existing real fused observed_all scalar objects: one existing RAW frame and
one synthetic boundary-code frame, full23,109,632B image+padding equality,
source unchanged, entire histogram packet and reduced stats equality.
ASAN/UBSAN instrument the new scheduler/harness; unchanged scalar math objects
are reused, with their earlier algorithm sanitizer/parity evidence inherited.
No on-device NEON/runtime performance result is claimed by these host checks.

Only resident.o is rebuilt for production,33 original link objects reused;
imports/versions/exports/DT_NEEDED match p. No camera operations were performed.
Rollback restores p's DSO.
