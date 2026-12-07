# Nightjar Weather v0.4.2 verification

Date: 2 December 2026 (UTC)

## Installed scope target
This record applies to the existing OneDrive-synced `GribAnalysis` repository. A staged copy or package is not installation. Verify final filenames and content in the synced repository after upload.

## Implemented
- Dashboard-first background GRIB/chart restore with task, filename and measurable progress.
- SHA-256 replacement detection, decoded-GRIB cache, persisted KAP index, bounded I/O hashing and monitored-folder refresh. CPU decode remains serial pending Surface benchmark.
- Progressive visible/zoom-appropriate KAP tile requests, external-source retention, Natural Earth offline fallback and non-navigation wording.
- Independent exact-time mean wind/gust plus pressure, temperature, supported waves/currents; arrows/barbs, contours, pointer values, station deltas and fixed-point meteograms.
- Model/run history, latest-run selection, persistent file/batch toggles, nine presets, units/time-zone settings and day/night.
- 0%-coverage presentation exclusion without inventory deletion; separate outside-grid/no-usable-match reasons.
- Separate collapsible station selection, A–Z observations table near the plot, and full left-pane collapse.

## Automated/container results
- 47/47 Python tests pass: 36 prior regressions, five dedicated reliability tests and six dedicated Stage 4B tests.
- Python compile, JavaScript syntax, HTML parse and whitespace/diff checks pass.
- Empty-state dashboard HTTP startup benchmark passed five launches: 0.311–0.478 seconds, 0.350-second median to `/api/status`. This proves dashboard-first control flow only; actual owner GRIB/KAP timing is laptop-only.

## Preserved/gated
All v0.4.1 station/provider, cache, comparison, KAP, GRIB replacement and diagnostics behaviours remain. No Stage 5 boat-log replay, Expedition integration, score/ranking, blend/export, UKV or GRIB1 support was added.

## Outstanding Surface checks
- Cold/repeat dashboard and first-chart times versus the approximately 90-second v0.4.1 baseline.
- Responsiveness and displayed progress during the real six-GRIB/full-KAP workload.
- `scripts/benchmark_decode.py` with cold/warm filesystem cache before any decode-worker increase.
- Full-library broad-first/detail-by-zoom visual alignment and offline restart.
- Settings/cache retention, actual same-name replacement/failure, actual Stage 4B layer availability and touch/resize.
- Provider refresh reconfirmation. Station refresh and basemap load already passed in the owner's v0.4.1 trial; slow basemap loading remains open.
