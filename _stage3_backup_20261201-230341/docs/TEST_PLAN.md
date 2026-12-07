# Test and acceptance plan

## Automated checks

`python -m unittest discover -s tests -v` covers bit packing boundaries, grid scan order, longitude/time conversion, ERDDAP CSV normalisation, SQLite upsert and copied Expedition sparse-row inspection. GitHub Actions runs the same suite on Windows.

`verify_supplied_samples.py` is the private-data integration test. Expected result:

- AROME 89/89 fields decoded.
- ICON-D2 91/91 fields decoded.
- Copernicus NWS 80/80 fields decoded.
- UKV rejected as non-standard/encrypted.
- Expedition copy identified as v12.6.6 with 129,606 records.

## Home acceptance on target Surface

1. Install and launch from PowerShell; confirm the UI opens without an internet connection.
2. Import each standard sample; compare counts and extents with `SAMPLE_DATA_FINDINGS.md`.
3. Attempt the UKV sample; confirm the error is understandable and the app remains usable.
4. Refresh observations online, then disconnect Wi-Fi/Starlink and restart; confirm cached stations remain visible and are labelled by age.
5. Use AROME/ICON files and observations from an overlapping date; verify a selected station shows separate observed and model lines.
6. Change day/night mode and comparison window; restart and confirm retained imports/settings.
7. Save a diagnostic and inspect that it contains no exact GRIB file path or credentials.
8. Select Stop app; confirm port 8765 closes and no Python process remains.

## Resilience checks

- Truncated GRIB upload.
- Random text renamed `.grb`.
- Duplicate file import.
- Observation HTTP timeout and malformed row.
- State database restart.
- Browser reload/close versus explicit Stop app.

## Resource checks still required on BRULU-SURFACE

Record idle and import-time CPU, working-set memory, import duration, chart latency and battery impact with Expedition open. Proposed initial targets, pending owner acceptance: idle memory below 250 MB, idle CPU below 2%, sample import below 10 seconds each, UI interactions below 250 ms, and no observable Expedition/network/log disruption.

## Observation refresh patch checks (0.1.1)

- Automated URL test: station quotes are `%22`; `>` and `<` are `%3E` and `%3C`; query separators remain valid.
- Automated partial-failure test: a simulated M3 HTTP 400 does not prevent M2 and M5 from being parsed, and the captured error excerpt is no longer than 512 characters.
- Automated offline-retention test: a simulated total network failure stores no new rows and leaves a pre-existing cached station reading unchanged.
- Live check when network policy allows: refresh M2, M3 and M5 and inspect the per-station status, URL and row count in a saved diagnostic.
- Target-laptop offline check: perform one successful refresh, disconnect Wi-Fi/Starlink, refresh again, and confirm the same station readings remain visible with their original observation times and increasing ages.

## Interactive map and valid-time patch checks (0.1.2)

- Automated layer tests: a selected valid time with matching U/V fields returns wind points and knots; a scalar-only time returns its decoded parameter, native units and finite range.
- Supplied-sample integration: decode AROME, ICON-D2 and Copernicus NWS, then request the first, middle and last plottable valid time from each file. Every request must return non-empty points and the requested GRIB valid time.
- Browser syntax/static check: run `node --check src/nightjar_weather/web/app.js` when Node is available; the shipped app still has no Node runtime dependency.
- UI check: select each forecast from its card and coverage rectangle; confirm only that forecast is highlighted and **Fit selected** frames it.
- Interaction check: wheel/button zoom, pointer-drag pan and reset must preserve coastline, forecast layer, coverage outlines and buoy markers.
- Time check: move the slider and use previous/next/play. Confirm the timestamp, parameter/range label and decoded grid display change together, not only the coverage outline.
- Offline regression: with network disconnected, restart with retained imports and cached buoys; confirm map/time controls and station cards work, and an observation refresh failure retains the existing readings.


## 0.2.0 Stage 2 verification
Automated coverage now includes:
- Marine Institute encoding, units-row parsing and independent M2/M3/M5 success/partial/total-failure cache retention.
- NDBC standard meteorological parsing, m/s-to-knot conversion, pressure/temperature/wave fields and malformed-row isolation.
- In-place migration of a pre-0.2.0 observation database without loss of cached rows.
- Station disable/enable semantics, retained history, source-specific stale status and exclusion reasons.
- Existing GRIB decoder, map-layer and storage regressions.

Manual trial-laptop acceptance:
1. Confirm Local v0.2.0, five station definitions and default five-minute interval.
2. Refresh online; verify each source/station has its own result and one failure does not remove other/cached readings.
3. Disable 62103, restart, confirm it remains disabled and its cached history remains; re-enable it.
4. Disconnect internet, restart and confirm cached summaries, statuses, map, GRIB controls and comparison remain usable.
5. Inspect a diagnostic for provider/station URLs, bounded errors and no imported-file paths.
6. Confirm no Expedition files, database, configuration or connection are opened or modified.

Basemap acceptance remains blocked: no official OpenSeaMap package was integrated. A future package test must verify exact Solent, Channel/approaches and Irish Sea coverage in that order; package licence/notices; visible attribution; offline restart; and pixel/coordinate alignment against known station positions and GRIB corners. Public tile prefetching is forbidden.
