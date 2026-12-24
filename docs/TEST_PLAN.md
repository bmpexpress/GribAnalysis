# v0.7.9 verification additions
Automated: `tests/test_v079.py`. Run the suite with and without NumPy. On the laptop:
1. Start the app with the chart folder set. Check the progress text, and that the charts in view become sharp first.
2. Move and zoom for several minutes. Check that charts stay sharp, that no area stays blank, and note Chrome's memory.
3. Open Live Boat Data. Check the three rows of buttons and text.
4. Set the map to the Solent and download UKV for 12 hours. Check the note, the size estimate and that the forecast covers only that view.
5. With Expedition connected, check that the track follows the boat, and try each track length.
6. Open the scoring matrix. Check the boat table, then **Show boat readings**.
7. Reload the page and wait 15 seconds: the app still works. Close the page and wait 15 seconds: the app has stopped.
8. Still to do from v0.7.8: TCP or log input, waypoint messages, and a session of several hours.

# v0.7.8 verification additions
1. With Expedition connected, compare Ground wind with Expedition's GWD and GWS, and check that the boat symbol points along the heading.
2. Leave it running for 10 minutes and check that Gust is the highest ground wind seen.
3. Show the charts, move and zoom for several minutes, and note Chrome's memory. It should level off.
4. Tick a wind and a current forecast, click the map and check every panel of Fixed Point Forecast.
5. Open the scoring matrix and check the overall agreement and its station list.
6. Remove a forecast, check the file is still in its folder, and scan again.
7. Stop and restart both connections.

# v0.7.7 verification additions
Automated: `tests/test_v077.py`. Run the suite with and without NumPy. On the laptop:
1. Start the app and check that the version is v0.7.7 and every tool is on the ribbon.
2. Scan `C:\ProgramData\Expedition\grib`. Files appear quickly, `.gre` files are not listed and the ribbon shows the loading symbol. Other windows stay usable.
3. Map AROME with heatmap and barbs. Pan: colours stay in place. Zoom: the number of barbs changes. Compare a few values and directions with Expedition.
4. Press **Now**. The time moves to the forecast time nearest the present.
5. Switch between two stations. A loading symbol appears instead of the old chart.
6. Download UKV for 12 hours and map it.
7. Restart. Forecasts return without another scan.
8. Connect live boat data. Check the arrow direction, and compare waypoint and derived ground wind with Expedition.

# v0.7.0 verification additions
- Assert runtime/package/document version consistency.
- Cold-load the page with expanded Forecast Layers and prove no `resizeFrame` exception.
- Select two forecasts and verify combined overlay requests, independent styles and stable primary time.
- Verify scalar interpolation fills coverage and vector interpolation uses U/V.
- Verify a 5 kn barb uses a half barb, 10 kn a full barb and 50 kn a pennant.
- Verify Fixed Point Forecast includes separate speed and 0–360° direction regions.
- Drag the comparison Y-axis and reset Auto.
- Trigger refresh from Live Weather.
- Feed synthetic Expedition values and verify source readouts plus 5 s/30 s freshness thresholds.
- Real TCP port, field mapping and non-interference remain onboard/manual gates.

# Historical v0.6.2 verification additions

## Automated
- Confirm package and project versions are both 0.6.2.
- Confirm all six functional windows are closed in the initial markup and the map fills the workspace.
- Confirm the GRIB overlay panel is edge-docked, minimisable and wired to its controller.
- Confirm live observations and the meteogram are separate from the analysis window, true wind direction has its own region, and no histogram markup or renderer remains.
- Confirm the toolbar exposes a directly labelled scoring matrix action.
- Run all prior GRIB, KAP, station, replay, Expedition, persistence and comparison regressions. Expected total: 68 passing tests.

## Laptop/UI acceptance
1. Start v0.6.2 and confirm only the full-size map is visible below the top bar.
2. Open, drag, resize and close each of Forecasts, Stations, Live data, Analysis, Scoring matrix, Expedition inputs and Meteogram. Confirm the map remains usable underneath.
3. Expand and minimise the GRIB overlay panel and confirm it remains at the upper-right edge rather than crossing the map centre.
4. Select a station and verify wind speed and true wind direction do not overlap. Click a clear map point and verify the meteogram opens separately.
5. Resize the browser at 100%, 125% and the Surface's normal scaling; confirm the map is not stretched or clipped to part of the workspace.

# v0.6.1 verification additions

## Automated
- Parse live NMEA position and true wind into a boat observation.
- Rank two forecast models using only their common matched observation timestamp.
- Verify user MAE/MAAE limits produce bounded 0–100 component/agreement scores.
- Identify a `grbenc01` sample with the actionable encrypted-package message.
- Run all prior GRIB, KAP, station, replay, persistence and UI-source regressions.

## Laptop/onboard
1. Confirm Expedition 12.11.17 remains normal before, during and after Nightjar connection.
2. Test TCP stream and read-only log tail separately; disconnect/reconnect without restarting Expedition.
3. Confirm the moving boat row updates position, TWS and TWD and can be selected for comparisons.
4. At one boat and one station window, record common sample count and rank; vary both limits and confirm only scores/rank change, not actual observations.
5. Confirm map/chart regions resize without stretched geography or wind-direction overlap.
6. Import a standard UKV GRIB2 export and confirm UKV visualisation, station/boat matching and ranking eligibility.

The encrypted `.gre.txt` sample cannot satisfy step 6; retain that check as pending until a standard export exists.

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


## 0.3.0 Stage 3 evidence, chart-axis and layout verification

Automated checks:
- Comparison responses use explicit UTC window start/end and actual provider observation timestamps.
- A 3-hour request excludes a five-hour-old reading while a 6-hour request includes it; SQLite timestamps are cast to numeric epoch values.
- Evidence includes model/run/file identity, signed/absolute wind error, bias, MAE, RMSE, matched/eligible counts, coverage and exclusion reasons.
- Forecast samples outside the model grid, forecast valid range or 90-minute time tolerance are ineligible.
- No score or ranking field is returned; the evidence status requires G2 approval.
- Configured station 62107 is Sevenstones Lightship, not Seven Sisters.
- External basemap scanning is recursive for PNG/JPEG/WebP, rejects traversal, stores explicit bounds and does not copy images into app state or Git.
- `node --check` covers both browser scripts. When Node is available, the pure chart-axis test verifies that a wider chart receives at least as many ticks as a narrow chart, uses a no-larger step and formats UTC times.

Browser acceptance:
1. Select a station with cached observations and switch through 3, 6, 12, 24 and 48 hours. Confirm both plotted observations and x-axis date/time labels change on every selection.
2. Compare point tooltips with provider timestamps from `/api/observations`; confirm points use those actual UTC times rather than equal index spacing.
3. Drag both vertical panel handles and the horizontal map/chart handle. Confirm the map and chart redraw without clipped or overlapping labels. Resize the browser from 1080p down to the stacked layout and back.
4. At narrow and wide chart sizes, confirm ticks thin/add automatically, show date on day boundaries/long windows, and remain readable. Confirm the chart says UTC.
5. Inspect the evidence table: model/run identity, matched count, coverage, bias, MAE and RMSE must agree with an independently calculated fixture. Confirm there is no 0-100 value and no ranking.
6. Enter the synced `ref files\basemap` path, scan, select a supported image, set verified west/south/east/north bounds, enable it and pan/zoom. Confirm cropping and station/GRIB alignment, visible non-navigation wording and offline restart. Disable it and confirm Natural Earth returns.
7. Launch from the repository with `run.ps1` and verify it uses `python -m nightjar_weather` with `src` on `PYTHONPATH`.

Stage 2 acceptance record (owner confirmation, 1 December 2026):
- **Complete:** Bryn confirmed all Stage 2 acceptance checks passed other than the Expedition non-interference check.
- Passed evidence includes live readings for Channel Lightship 62103 and the station called “seven sisters” in feedback; the configured identity is Sevenstones Lightship 62107.
- **Deferred, not passed:** the Expedition non-interference check cannot currently be run because Bryn cannot access Expedition. It is carried to a later version and does not block Stage 3.
- The deferral must not be reported as a pass. When Expedition becomes available, verify that Nightjar does not open or modify Expedition files, database, configuration or network connections and record the result here.


## 0.4.0 Stage 4A acceptance
1. Confirm `Local v0.4.0`, seven station definitions, and independent EGHI/EGHH checkboxes. Refresh online; verify each reports UTC time, wind in knots, pressure in hPa and temperature in °C, or a station-specific failure while all other sources continue. Restart offline and confirm cached METARs remain.
2. Select the external `ref files\basemap` folder. Choose `L10-336-504-16-16_10.kap`, `L12-1368-2032-16-8_12.kap` and `L14-5488-8120-16-16_14.kap` in turn. Verify automatic bounds/scale, visible attribution and non-navigation wording, Solent coastline/station alignment, pan/zoom cropping and Natural Earth after disable/offline restart.
3. Scan the root `ref files` folder. Verify ARPEGE 719/719, ECMWF 384/384, ICON-EU 650/650 and MFWAM-AROME 378/378 with no warning; inspect first/middle/last map times. On the Surface, record initial import time and map responsiveness for the 24.8 MB MFWAM file.
4. With a live EGHI or EGHH observation whose UTC time falls inside an atmospheric forecast, open the station comparison and confirm ARPEGE/ECMWF/ICON-EU matched samples. Confirm a wave-only file is not presented as wind evidence.
5. Disconnect networking and repeat KAP selection, forecast playback and cached-station display. Confirm no request is made to a public map tile service and the original KAP/GRIB files remain unchanged.
6. Confirm no Stage 4B mean-wind/gust overlay switches, score/ranking or Expedition connection is claimed in this release.

## 0.4.0 moved-GRIB-folder startup regression
Automated acceptance adds three cases:
1. Start with no saved GRIB folder and confirm status requests a folder selection without failing construction.
2. Persist a folder path, remove or leave that folder absent, restart the real loopback HTTP server, and confirm both `/api/status` and the browser page respond. Confirm the stale path is reported unavailable, the replacement notice is present, the startup diagnostic is bounded, the configured refresh interval remains unchanged and a cached observation is still present.
3. Select a valid external directory, close the first application instance, restart against the same state database and confirm the exact directory is reused, marked available and does not request replacement.

Run the complete suite, Python compilation and browser JavaScript syntax check after these cases. This is an in-place source fix; creating or testing a separate staged package is not installation verification.

## v0.4.1 verification matrix

### Automated/container checks
- Run all legacy tests plus `tests/test_v041.py`; expected current total: 36 passing.
- Compile every source/test Python file and run `node --check` on both JavaScript files.
- Verify the seven-station baseline remains in the catalogue, plus the six added permitted stations.
- Parse a Met Éireann summer local-time fixture and prove UTC conversion/quality labelling.
- Prove circular direction wrap (`359°` observed vs `1°` forecast = `+2°`), MAAE and retained speed pair.
- Replace a same-name GRIB fixture with invalid content; require per-file failure plus prior verified backup retention.
- Restart after file and batch exclusion settings; require exclusion remains and the source file still exists.
- Index two calibrated synthetic KAP tiles plus an unsupported image; require only the analysis-area tile and a skipped reason.
- Decode every actual revised `.grb2` in external `ref files`; retain filename, bytes, SHA-256, product, UTC run/valid range, field counts, warnings and duration.
- Index and render the three actual Solent KAP levels (10/12/14), checking SHA-256, calibration, scale and PNG output.
- Run live observation refresh separately from offline/cache tests. A sandbox policy/network failure is blocked evidence, not a station-regression failure.

### Target-laptop-only checks
1. Confirm the OneDrive-synced repository itself contains v0.4.1 files; do not treat a downloaded/staged archive as installation.
2. With Wi-Fi off, restart with cached observations, saved station filters/collapse state, saved GRIB exclusions and an unavailable/moved GRIB folder. Confirm the server/UI starts and Natural Earth or cached KAP derivatives render.
3. Point Select all at each full supplied KAP package. Pan/zoom across seams, verify scale changes, crop/fit, station/GRIB alignment, skipped diagnostics, attribution and fallback.
4. Replace a real watched GRIB under the same filename, rescan and verify fingerprint/run/valid values change. Then try a damaged replacement and verify the previous usable copy label.
5. Refresh all 13 configured stations online. Record each provider/station result independently; disconnect and verify cached readings/status remain.
6. Confirm grouping/search/freshness/type/variable filters and file/batch exclusions survive restart without changing station collection or deleting forecasts.
7. Measure full chart-index time, first KAP decode, AROME/MFWAM/Copernicus IBI import time, memory and UI responsiveness on ARM64.


## v0.4.2 split acceptance suites

Automated reliability regressions are in `tests/test_reliability.py`; Stage 4B forecast behaviour is in `tests/test_stage4b.py`. The full suite contains 47 tests. Reliability covers dashboard-first construction, unchanged-cache reuse, same-name replacement fingerprinting, progress detail and 0%-coverage presentation exclusion. Stage 4B covers exact-time mean/gust independence, layer catalogue/units, fixed-point meteograms, nine presets, latest-run selection and settings retention.

### Target-laptop checks still required
1. Measure cold dashboard-open, cold first-chart, repeat dashboard-open and repeat first-chart times with the actual remembered GRIB/KAP folders; compare with the owner's approximately 90-second v0.4.1 baseline.
2. During scan, decode, chart indexing and first KAP render, verify pointer/resize/panel controls stay responsive and task/filename/progress change.
3. Run `scripts/benchmark_decode.py <GRIB folder>` with cold and warm filesystem cache. Do not increase decode workers unless the gain is repeatable and responsiveness is not worse.
4. Replace a same-name GRIB, then replace it with an invalid file; verify changed identity and previous-usable retention.
5. Restart offline; verify Natural Earth/KAP fallback, cached observations, decoded-GRIB cache, basemap index, pane layout, theme, units, time zone, file toggles and station filters.
6. Check broad Channel/southern-Ireland coverage first, then detailed KAP tiles by view/zoom. Confirm weather-analysis-only wording and no source assets inside Git.
7. Check actual mean/gust/pressure/temperature/wave/current availability, missing-gust time stability, pointer values, station deltas and a fixed-point meteogram.
8. Reconfirm station refresh and basemap load; these passed the owner's v0.4.1 trial, while slow basemap loading remains the performance focus.

## v0.5.0 Stage 5 and trial-feedback verification
### Automated
- Parse sparse pair rows, invalid/missing fields and Excel UTC serials without writing the source.
- Verify two known ground-wind vector cases, circular direction and explicit missing-input output.
- Cold-index a copied log, verify size/mtime/SHA-256 before and after, reuse unchanged index, select a UTC start and restore source/start after constructing a new Application.
- Exercise eight concurrent settings writers plus repeated `/api/status` data construction; no SQLite `InterfaceError` is acceptable.
- Index synthetic west/east KAPs twice; second run must report reused metadata and zero reindexed charts. Query an affected viewport and verify actual east tile bounds are returned with `truncated=false`.
- Retain all v0.4.2 replacement, cache, station, layer and comparison regressions.
- Parse HTML identifiers and run JavaScript syntax plus Python compilation.

### Supplied copied-log evidence
Record cold/repeat index time, current/peak memory, row/position/ground-vector counts, timestamp gap count and source hash. The 2 December 2026 container run is recorded in `V050_VERIFICATION.md`.

### AMD64 Python 3.14.7 trial
- Capture `/api/basemap-tiles` for the exact blank east-of-Isle-of-Wight viewport. Verify every returned bound, visible/selected counts, scale, truncation and gap samples; compare to browser fallback/draw. Do not infer continuity from aggregate bounds.
- Confirm the full chart index reports unchanged charts reused after restart and compare cold/repeat duration.
- Record nine-GRIB cold/repeat durations and process current/peak memory at startup peak and steady state.
- Overlap one explicit manual folder scan with status polling, settings writes and viewport requests for at least five minutes. Confirm no periodic or startup scan occurs. No `InterfaceError`, list-as-path, JSON-null or `NoneType.replace` error is acceptable.
- Reproduce a same-name replacement while OneDrive/antivirus holds the file. Confirm retries are bounded, the prior usable file remains selectable, and the error is explicit.
- Visually inspect compact sections/colours, one-pane collapse, unavailable-layer greying, each display style, live station wind, histogram, north-crossing TWD and replay restart.

### ARM64 Surface
Repeat cold/offline restart, cache/settings/replay restoration, full workload memory, touch/resize, shutdown and provider refresh. Keep AMD64 and ARM64 evidence separate.

## v0.5.1 regression and laptop acceptance

### Automated
1. Construct an app with a configured GRIB directory, run startup restore and assert `scan_folder` is never called; status must report manual/automatic=false.
2. Supply adjacent visible KAP metadata at different scales and assert both tiles are selected, sampled gaps are empty and fallback is false.
3. Verify replay source contains progressive slicing, >=60-second barb spacing, black colour, wind-from geometry, speed/jump controls and tooltip fields.
4. Verify DOM order puts live table in the first analysis grid, direction/histogram in later independent regions, delta in its own note, and basemap/support controls at pane bottom.
5. Run all Python tests, Python compile, `node --check`, HTML parsing and whitespace/diff checks.

### Owner laptop
1. Confirm Local v0.5.1 and time dashboard availability. Leave it open beyond 30 seconds and verify no GRIB scan starts. Select **Scan now** once and record per-file cache status and duration.
2. Pan/zoom the actual KAP library east of the Isle of Wight. Save tile diagnostics and confirm whether the selected bounds cover the viewport; distinguish missing source/skipped chart from selection or drawing.
3. Confirm black/larger map text and arrows in both themes, menu-only collapse, pane order and non-overlapping speed/live/direction/histogram/evidence regions.
4. Replay the copied log at multiple speeds, jump to a known UTC, verify no future track is shown, one-minute black barbs follow elapsed positions, shafts face the wind source, and hover fields match the log.
5. Repeat offline restart, full-workload memory/timing, OneDrive/antivirus replacement and ARM64 acceptance from the existing plan.
