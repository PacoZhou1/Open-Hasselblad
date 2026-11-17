# ProRes RAW camera metadata candidate

This release adds ISO, CCT and a native calibrated WB curve to the existing
recording pipeline. It was permanently installed as 20261116c with the user's
authorization. A normal power cycle verified automatic loading of the new
supervisor and metadata libraries. The 20261116b fallback remains available.

## Capture and provenance

- AE values come from the existing native AE caller's completed output. There
  is no extra AE/AF run, control command or sensor-register write.
- The AWB snapshot reads the pinned native context accessor and the camera's
  calibrated 11-point manual WB table. The table is anchored to the native
  RGB gains at the clip's captured CCT, retaining its as-shot green/magenta
  balance. It is not fitted to the current scene.
- The standardized ISO is the native exposure index matching the camera UI.
  The native video ISO is retained separately; in the actual test these were
  200 and 400 respectively. The recorded shutter value is the native video
  integration time, not a value inferred from the UI.
- Native Tint is a camera-specific integer. It is not advertised as Resolve
  Tint units. Its effect is present in the as-shot RGB gains; the latest
  candidate additionally preserves the integer in a namespaced metadata key.
- If the native snapshot is unavailable, no captured ISO/CCT/curve is invented.
  The frame CCT is zero (unknown) and the legacy WB fallback remains available.
  A host decode comparison found CCT zero decodable with identical pixels.
- WB is currently frozen at the beginning of a clip. Matching a changing
  automatic-WB preview throughout a long take has not been validated.

## Software behavior actually verified

The six-standard-key 25fps device variant recorded
`X2V_PRR_20261116_203929.mov`: 138 frames, 5.52 seconds,
zero dropped/lost frames, zero capture error, ISO 200, CCT 4934K,
native Tint 25, and the 11-point WB curve.

- Resolve 21.0.4.5: clip-level ISO, Exposure Bias and Color Temperature controls
  work. Exporting the same frame at ISO 400 and at ISO 200 / +1 EV produced
  identical pixels. 3500K and 6500K produced distinct WB results.
- Final Cut Pro 12.2: native camera ISO/CCT and editable RAW settings appear.
  +1 EV and 3500K were confirmed to change the same paused viewer frame.
  Final Cut's ISO dropdown was observed; a separate ISO-only image export was
  not performed there. The test library currently retains the 3500K test edit.
- Apple's Standard conversion exposes no independent Tint control. The missing
  control is not evidence that as-shot tint was lost. A custom RAW conversion
  plug-in requires a supported SDK/interface and sensor-specific calibration;
  neither a Tint slider nor a custom plug-in has been implemented here.
- Camera-native WB gains and the WB curve evaluated at 4934K agree within
  6e-8. This checks metadata consistency, not HNCS/display color matching.

## Build scope and remaining validation

`build.py` retains the accepted 24fps AB + passive AE cache link and the
accepted 25/30fps G links. Only resident metadata handling, the MOV writer,
its struct-size-dependent vrec caller, and the native metadata reader change.
Tracking, sensor modes, ISP correction and RAW preprocessing objects are kept.
All three libraries compile. The latest eight-key writer (the six standard
keys plus native video ISO and native Tint) passes a host container check.
The installed release also passed camera start/stop/save trials at 24fps
(75 frames), 25fps (84 frames) and 30fps (101 frames), all with zero reported
dropped/lost frames or capture errors. Native ISO/CCT/WB data and eight movie
metadata keys were read back from each saved clip. These are short integration
tests, not a new long-duration frame-rate qualification.

Color-temperature adjustment is not proof of exact native-preview color.
The existing fixed color matrix, its multi-illuminant behavior, exposure
scaling and the NLE display transforms still need controlled comparison.
No complete color-match, HDR-match or independent RAW Tint support is claimed.
Old clips with unknown shooting ISO/CCT are not relabeled.

Installation evidence: `releases/x2v-20261116c/receipt.json` and
`local-verification/prr-metadata-20261116/install/cold-boot.json`.
After restart, the selected 25fps video standby and native AF-C were healthy,
the camera reported no active error, and `/system` was mounted read-only.

Evidence: `local-verification/prr-metadata-20261116/`.
Build: `PYTHONIOENCODING=utf-8 .venv/bin/python native-video/experimental/prr-metadata-20261116c/build.py`.
