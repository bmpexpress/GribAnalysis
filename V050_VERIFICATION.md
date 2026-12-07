# Nightjar Weather v0.5.0 verification

Date: 2 December 2026 (UTC)

## Installed-scope target
This record applies to the existing OneDrive-synced `GribAnalysis` repository. Updating or packaging a working copy is not installation. The final section records the canonical cloud verification required after upload.

## Stage 5 copied-log replay implemented
- Reads only a user-selected copied Expedition `logfile.csv`; the source is never opened for writing.
- Builds a persistent local SQLite replay derivative keyed by the source SHA-256, so an unchanged copy is reused after restart.
- Restores source and selected UTC start time after restart; returns a bounded/down-sampled timeline for the map rather than retaining the full log in browser or Python memory.
- Reconstructs the logged track and wind history. Ground-relative wind is shown only for a complete vector case:
  - apparent wind + heading + GPS ground velocity (`AWS`, `AWA`, `HDG`, `SOG`, `COG`); or
  - logged true wind + current (`TWS`, `TWD`, `Set`, `Drift`).
- Each derived row carries the method, assumptions and missing input names. No live Expedition, NavLink or instrument access was added.

## Supplied copied-log evidence
Source: the two 30 November copies were byte-identical. Tested SHA-256: `9e64c9c2af151c727ef9603feb73f8407cdcabcc705d16452e0a2e6c753fd44e`.

Read-only full-file run:
- 44,526,064 bytes; 129,606 sparse data rows.
- 119,775 rows with a usable UTC field; first 13 September 2026 06:31:18.5088 UTC; last 17 October 2026 14:08:54.2688 UTC.
- 117,107 positions and 116,695 rows with enough inputs for one supported ground-wind method.
- 15 timestamp gaps over 60 seconds; maximum 1,622,818.022 seconds. Gaps remain gaps and are not interpolated.
- Source size, nanosecond modification time and SHA-256 were identical before and after indexing.
- Container cold index: 8.401 seconds. Unchanged repeat: 0.080 seconds and `cache_reused=true`.
- Container process memory: 27.5 MiB current / 29.3 MiB peak before; 32.1 MiB current / 33.7 MiB peak after cold indexing; 32.1 MiB current / 33.9 MiB peak after repeat.

These measurements cover copied-log indexing only. They are not a substitute for the AMD64 or ARM64 GRIB/KAP workload check.

## v0.4.2 trial diagnostics reviewed
Evidence files:
- `nightjar-diagnostic-20261202T154000Z.json`
- `nightjar-diagnostic-20261202T155131Z.json`
- `nightjar-diagnostic-20261202T174125Z.json`

All three report Select all enabled, index ready, `indexed_count=717`, `intersecting_count=709`, and `skipped_count=8`. The eight skipped Channel L16 KAPs report `KAP palette depth is inconsistent: header 0, binary 0`.

The earlier reports contain `GET /api/basemap-tiles` `IndexError`, `InterfaceError` and list-as-path `TypeError`; `POST /api/settings` contains a `NoneType.replace` error; `/api/status` contains `InterfaceError` and JSON-`NoneType` errors. The latest report records `InterfaceError` for both the ECMWF scan and `/api/status`; the earlier reports show the same ECMWF file decoded 384/384 fields. This cross-endpoint pattern is consistent with unsafe concurrent use of one SQLite connection, but the reports do not contain stack traces and therefore do not prove a root cause.

Mitigation in v0.5.0:
- all settings and observation database operations are serialized with a re-entrant lock;
- GRIB scans and basemap indexes have separate operation locks;
- JSON `null` settings fall back to the caller's typed default;
- unchanged decoded GRIB objects are reused by fingerprint within the process;
- same-name upload validation decodes once before replacement;
- Windows replacement uses bounded retry and preserves the existing destination when replacement fails.

The screenshot's `[WinError 32]` remains a separate real-file sharing case. Automated tests prove last-usable-copy retention and retry behavior paths; the actual OneDrive/antivirus lock must be repeated on Windows.

## Basemap investigation and changes
The report's aggregate bounds do not prove continuous coverage east of the Isle of Wight. Its empty `tiles` array is expected from a status/report response that excludes viewport tile payloads; it is not evidence that the browser requested or drew no tiles. The old `indexed_count` also mixed intersecting and skipped counts, so it was not the full calibrated-chart total.

v0.5.0 now:
- persists per-chart size/mtime signatures and reuses unchanged chart metadata across launches;
- reports full calibrated count, reused count, reindexed count, intersecting count, skipped reasons and sampled coverage gaps separately;
- returns actual selected tile names and bounds, visible-at-scale count, truncation state and coverage gaps for each affected viewport request;
- selects same-scale tiles by distance to the viewport centre instead of lexical filename order, which could consistently omit one side when capped;
- retains Natural Earth fallback and distinguishes no indexed coverage from selection/rendering failures.

Synthetic west/east viewport tests pass. The real KAP library and affected east-of-Isle-of-Wight viewport were not available in the container, so continuous real-package coverage, selected tile bounds and browser draw/fallback remain an AMD64 trial-laptop check.

## GRIB performance and memory changes
- Decoded values are packed in float32 arrays instead of Python float-object lists.
- The decoded-cache schema is bumped so old high-overhead objects are not reused.
- Identical content is memoized by SHA-256 in process.
- Upload validation no longer decodes the same payload twice.
- Status and diagnostics expose current/peak process memory plus recent cold/disk/memory-cache load timings and memory deltas.
- Folder hashing remains bounded; CPU decode remains serial until the supplied workload proves workers help.

The nine trial GRIB files were represented only by diagnostics, not physical inputs. Cold/repeat nine-file GRIB timing and peak/steady memory therefore remain laptop-only; no container number is claimed for that workload.

## Interface and analysis changes
- Compact GRIB lists are separated into Wind, Current/tide/wave and Other sections, grouped by model, sorted by import time, and colour-coded by model. Rows show name, run time and errors only.
- Weather-station selection, refresh, basemap, GRIB import and copied-log replay are in the single left pane. Hide menu removes only that pane and leaves the map/comparison workspace.
- The map menu is per selected GRIB: unavailable variables are disabled, each available variable has its own display-style submenu, and valid time is not changed by a missing layer.
- Fresh station wind is drawn on the map only for `live` station status.
- A separate circularly unwrapped observed-versus-model true wind direction plot and a signed wind-speed error histogram are added.
- MAE and MAAE headings have explanatory tooltips.
- Score/ranking remains disabled. This feedback is not G2 approval; the formula, common evidence set, minimum evidence and representative fresh GRIB gate remain unresolved.

## Automated results
- 55/55 Python tests passed: all 47 v0.4.2 regressions plus eight Stage 5/concurrency/index/UI/replacement tests.
- Python compilation passed.
- JavaScript syntax check passed.
- Full supplied copied-log index, repeat-cache and immutability checks passed.
- Synthetic west/east KAP selection and unchanged-index reuse passed.

## Laptop-only checks still required
AMD64 Python 3.14.7 trial laptop:
1. Open the affected east-of-Isle-of-Wight viewport and save both `/api/basemap-tiles` response and a diagnostic; confirm actual selected tile bounds, `truncated`, sampled gaps and visible fallback.
2. Time cold and unchanged-repeat full KAP index; confirm unchanged charts report reused rather than reindexed.
3. Time cold/repeat nine-GRIB load and record exposed current/peak memory at startup peak and steady state.
4. Reproduce the WinError 32 replacement while a scanner/OneDrive/antivirus handle is present; confirm the old usable file remains selectable.
5. Exercise simultaneous folder scan, status polling, settings save and basemap requests; confirm no SQLite `InterfaceError`.
6. Visually verify compact groups, one-pane collapse, per-GRIB styles, live station arrows, histogram, circular TWD plot and replay controls.

ARM64 Surface:
- Repeat startup/offline/cache, full workload memory, touch/resize and shutdown checks. The AMD64 diagnostic evidence does not prove ARM64 behavior.

## Canonical repository verification
After upload, list and re-download the changed canonical files, compare SHA-256 with this working copy, and confirm version `0.5.0`. Record cloud verification separately from local tests. Staging or uploading a package alone must not be reported as installation.

## Canonical OneDrive verification completed
- Before replacement, the complete 27-item repository root was copied to sibling `GribAnalysis_v0.4.2_backup_20261202`; its root and nested folders were listed successfully.
- The canonical `GribAnalysis` files were replaced in place with their original filenames. New files are `V050_VERIFICATION.md`, `src/nightjar_weather/replay.py` and `tests/test_stage5.py`.
- Twenty-five changed/new canonical files were re-downloaded after replacement and compared byte-for-byte by SHA-256 with the tested working copy: 25/25 matched, zero mismatches.
- Canonical `pyproject.toml` and `src/nightjar_weather/__init__.py` both identify version 0.5.0. No suffixed temporary upload names remain in the listed canonical folders.

This verifies the canonical synced repository content, not execution or installation on either Windows laptop. The AMD64 and ARM64 checks above remain open.
