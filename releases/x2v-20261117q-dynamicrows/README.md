# 20261117q permanent delivery candidate

Prepared on the host. The q DSO, the blackbox q session and the blackbox q
supervisor are byte-identical to the first tested q take. No existing runtime,
camera file, firmware, graph, calibration or preference is changed by building
this package. Installation and persistent boot publication are separate steps.

## Runtime

* 24/25: `libx2v_vot24_histogram_20261117i.so` and
  `libx2v_vot25_histogram_20261117i.so`, with their existing 24/25 graph files.
  Both had one prior short ProRes RAW recording with fused histogram samples.
* 30: `libx2v_vot30_dynamicrows_20261117q.so`, SHA-256
  `045d365d4e77fe2b6ae2d09198388d03d0ca4766a5941b2016dcca822c1722f6`.
  Its two temporary device takes wrote 681 and 907 frames, with zero observed
  source gaps, owned drops and lost frames. These short takes are not a proof
  that every later or longer recording is gap-free.
* All rates use the staged 17s GUI, 17h GUI loader, 17g observer and capture
  entry, 17f AF startup helper, 16c preference/guard components and 17b motion
  capture. Histogram and image preprocessing remain enabled.
* `dependencies.tsv` pins 107 inherited files, including the complete 17s and
  17n GUI trees and the 17b fallback dependencies. It is checked once as a
  single local `sha256sum -c` batch by `stage.sh`; SHA equality covers content
  and length. The manifest records each dependency's source release.

The previously observed 24-to-photo `camera-test` SIGBUS and older 30fps
initialization crashes remain recorded in their original evidence. The q 30fps
fix and the two successful takes do not establish the cause of the former.

## Boot and space

Weston selects the lexically greatest `x2v_product_boot_*.sh` under system.
The final published wrapper `x2v_product_boot_20261117q.sh` runs the unchanged
17b boot with an explicit **system** stub as its next step. The 17b boot checks
that system stub before waiting for `/blackbox`, then waits for stock service
and storage, recovers the tracking-preference ledger, and runs the stub. The
stub verifies both q scripts and then starts the tested q supervisor. A missing
or modified q script makes the stub exit before taking over the stock GUI.

To create the necessary space, stage backs up, verifies and retires **only**
`/system/lib64/libx2v_vot30_writerfix_20261117g.so` (186272 bytes, SHA-256
`356e55c96a75223d31bd18210b563dfbebe0162273e8fc10b9062f5e61e1f2e2`).
Neither the new q session nor the 17b fallback session uses this file. Old
temporary 17g/17i sessions *do* need it for 30fps and require it to be restored
before use. The exact source copy is also retained in
`releases/x2v-20261117g-full-review-candidate/files/system/lib64/`.

`stage.sh` verifies the device copy and backup, checks actual allocated blocks,
requires a single link and checks visible process maps. It checks free space
again **after** retirement. The q DSO, stub and later boot each have a rounded
allocation budget, with at least 131072 bytes additionally free. Actual
`statfs` and hash results, rather than the old 49-block snapshot, decide.
Existing blackbox q scripts are reused only if their hashes already match;
all old diagnostics and q take evidence are retained.

## Operator sequence

The operator keeps the camera in stock photo-ready mode with no owned video
session or recording. Extract this package archive into
`/blackbox/x2v-permanent-20261117q/`; this creates `payload/`, `scripts/` and
`dependencies.tsv` there, without touching `/system`. The device's normal
transport and staging scripts belong to the authorized camera operator.

1. Run `sh /blackbox/x2v-permanent-20261117q/scripts/stage.sh`. Success prints
   `STAGED_Q_WITH_17B_BOOT_UNCHANGED`; inspect
   `dependencies-check.log`, the verified backup and free space. The stage
   requires the existing 17b supervisor, a fresh photo/down state, and no
   mapped old/new 30fps DSO. An interrupted stage leaves 17b boot selected;
   normal errors try to restore g30 from the verified blackbox backup.
2. Activate `/blackbox/x2v-dynamicrows-20261117q/supervisor_q.sh` using the
   already tested photo-only handoff. The proven functions are in
   `local-verification/30fps-dynamic-rows-20261117q/device/native_observe17q_runner.sh`
   (`terminate_gui_task` and `launch`). Do **not** run the whole old trial
   runner: its cleanup deliberately removes q and restores i24. Confirm the
   new supervisor PID, GUI readiness and 17h loader mapping.
3. At 24 and 25, record about 3 seconds each with histogram progress, verify
   frames/metadata and clean stop; at 30 repeat the same short check. Exercise
   Menu, Playback and return to ordinary photo mode. Preserve each result and
   any failure; do not publish if a required check fails. Recheck photo/down.
4. Run `sh /blackbox/x2v-permanent-20261117q/scripts/publish.sh`. It accepts
   only the active q supervisor in photo/down, a complete stage marker and
   exact installed q hashes. It writes the q boot as `.pending`, verifies it,
   then atomically renames it. Confirm q is the selected boot and `/system` is
   read-only. The operator decides whether to request one normal restart and
   must verify the new boot path afterward; publication alone is not reboot
   verification.

If q activation or checks fail, return to photo. For an already published boot,
run `rollback.sh unpublish`; it selects 17b without touching the live q DSO.
Then use the known photo-only handoff to run the 17b supervisor, verify photo
readiness, and run `rollback.sh restore`. This verifies the backup, requires
q30 unmapped, removes q's system DSO/stub and restores the exact old g30 file.
The scripts never remove the evidence directory or the retained blackbox q
scripts. An interrupted stage before publication may use `restore` after the
17b runtime is confirmed. The retained 17b 30fps path has the prior crash
limitation; fallback is a recovery path and must not be reported as q delivery.

`test_package.py` uses the real mksh actions in an isolated host filesystem,
with mocked statfs/mount/restorecon/process inventory. Its results are recorded
under `local-verification/30fps-dynamic-rows-20261117q/permanent-package/`;
they do not claim on-camera execution.
