### v0.7.9 - Faster and sharper charts, UKV by area, boat track and score
#### Charts
- Sharp tiles nearest the centre of the map load first. Before, a low-detail copy of every chart in view came first.
- Charts are cut into tiles in up to three low-priority helper processes, so several are prepared at once. Charts on screen come first. Up to 100 others in the analysis area are prepared in the background when the app starts, after a folder is chosen or after the area changes. This stops if less than 3 GB of disk space is free.
- Progress is shown at the top of the page. A tile that fails is tried three times before a message is shown.
- Tile size is chosen for a sharper picture. If the memory limit is reached, broad charts lose detail before detailed ones. The limit is now about 190 MB of tiles, up from 160 MB.

#### Forecasts
- The UKV download covers only the current map view. A note beside the button says so, and gives the estimated size for that view. Only the parts of each file that are needed are requested.
- GRIB2 packing template 5.2 (complex packing without spatial differencing) is supported.

#### Boat
- The track received from Expedition is drawn on the map, for the last 6, 24 or 48 hours. The line is broken where no position was received for 15 minutes. It can be turned off in Live Boat Data.
- The scoring matrix shows agreement along the boat's track below the station agreement. The two are never mixed. One boat reading a minute is used, so that frequent readings do not dominate or slow the page.
- Connection buttons, status text and raw data buttons are on separate rows.

#### App
- Reloading the page no longer stops the app. It stops about eight seconds after the last page closes. **Stop app** still stops it at once.
- Automated tests now cover TCP and log input, waypoint messages over UDP and a simulated eight-hour session.

### v0.7.8 - Ground wind, chart memory, fixed point forecast and overall agreement
**Correction to earlier results:** up to v0.7.7 the boat's TWS/TWD, which are relative to the water, were scored against forecast ground wind. Boat scores from those versions should not be relied on. Those readings are kept but are now left out of comparisons.

#### Boat data
- Expedition's ground wind, GWD and GWS (channels 94 and 95), is stored and scored. If it is not received, water wind plus current is used. In the Expedition format, wind worked out from apparent wind is shown but not scored.
- The same rule applies to the text and log inputs: without ground wind or the means to work it out, no boat wind is stored. An NMEA 0183 MWV true wind angle is now added to the heading instead of being taken as a direction.
- Gust is calculated as the highest ground wind of the last 10 minutes when Expedition sends none. It is labelled as calculated and is not scored.
- The boat is drawn as a hull pointing along its true heading: solid red for heading, white with a red outline for COG, and a circle when neither is known. Log replay uses the same symbol.
- **Stop connection** ends the Expedition input and keeps its settings.

#### Map
- KAP charts are sent as 512-pixel tiles at the size needed on screen. Tiles stay loaded while the map moves, and the total kept is limited to about 160 MB. Charts hidden under a more detailed chart are not loaded.
- The pointer box names the model, with its colour, on each line. Current direction is shown as the direction it flows towards.
- Each model keeps its own colour, from a set checked for colour-blind readers. Two models no longer share a colour until more than eight are loaded.

#### Fixed Point Forecast
- Shows every forecast ticked for the map, with a panel for each quantity, including current speed and direction.
- Axes use round steps and suit small values. Dots mark forecast times, and a dotted line joins times further apart than usual.
- Moving the pointer over the chart shows the values.

#### Forecasts, stations and scoring
- The × beside a forecast removes it from the app without deleting the file.
- **Stop connection** for station updates stops automatic fetching until resumed. **Refresh** still fetches once.
- The scoring matrix shows overall agreement: the mean over all weather stations common to the compared forecasts, with equal weight for each station.
- The default MAAE zero-score limit is 20°. A saved value of 45°, the old default, is changed to 20° once.

### v0.7.7 - Corrected GRIB decoding, background loading, UKV download and ribbon
**Correction to earlier results:** v0.7.6 and earlier decoded template 5.3 fields (spatial differencing, missing points) wrongly. Wind values, comparisons and scores made from such files with those versions should not be relied on; scan the files again.

#### Forecast files
- Correct template 5.3 decoding for first- and second-order differencing and both missing-value modes.
- Scans read only the file headers. Fields decode when needed and in the background, with NumPy when installed.
- A compact decoded cache replaces the pickle cache, so forecasts reopen after a restart without decoding. Forecasts whose last valid time is over 72 hours old lose their cache at startup.
- No raw copies of imported files are made. Old pickle caches and `grib-backups` copies made by the app are deleted at startup. Files in `imports` are left alone.
- `.gre` files are ignored. The default folder is `C:\ProgramData\Expedition\grib` when it exists and no other is saved.
- Met Office UKV can be downloaded on request from the Met Office open data on AWS (CC BY-SA 4.0).
- Forecast values at stations and along the boat's track are prepared in the background.

#### Map and charts
- The heatmap and arrows are fixed to positions on the earth and no longer move when panning.
- Arrows and barbs thin out or fill in with zoom. Wind arrows point downwind; they were 180 degrees wrong.
- **Now** button moves the map to the forecast time nearest the present.
- Station comparison shows a loading symbol instead of the previous station's data.
- Chart axis values have at most one decimal place, without trailing zeros.

#### Ribbon and boat data
- Every tool is an icon on the ribbon, with a loading symbol while work is running. "Local" is removed from the version.
- "Expedition Sources" is now "Live Boat Data".
- PGN 129284 and 129301 give waypoint readings under their own names, never as boat position. Multi-frame messages in candump input are joined.
- Expedition's own network format (`#0,channel,value,...*XX`) can be selected, with directions sent as true or magnetic. Damaged messages, commands and other boats are ignored. With "magnetic", directions are neither shown nor scored.
- Ground wind derived from water-relative or apparent wind is displayed as derived and unvalidated, and is not stored.

#### Stations
- Added Greenwich, Sandettie, E1 and Brittany (NDBC), and Alderney, Exeter, Newquay, Culdrose, Cherbourg and Brest airports (Aviation Weather Center).

- Airport reports are fetched four at a time, so the added stations do not slow a refresh.
- Met Éireann stations now work on Windows, which needs the `tzdata` package for Irish local time.

#### Dependencies and tests
- New: `requirements.txt` with NumPy, h5py and, on Windows, `tzdata`.
- Databases are closed when the app stops.
- Removed three duplicate test files and outdated checks; added `tests/test_v077.py`.

### v0.7.6 - Expedition decoding diagnostics and relative wind
- Decode PGN 128259 speed through water and 129291 true-north set/drift; retain raw diagnostics for unsupported proprietary PGNs.
- Decode PGN 130306 true-boat-relative wind with a true-heading reference; water-relative wind is not mislabelled as ground wind.
- Extend own-position validity to 60 seconds. Raw viewer omits HEX and provides clipboard copy.
- Proprietary PGN 126720 manufacturer-specific payload decoding, multi-frame navigation PGNs and validated water-to-ground wind correction remain outstanding pending protocol evidence.

### v0.7.5 - Expedition position and four-field UDP envelope
- Decode Expedition four-field !PDGY,PGN,255,Base64 messages alongside the existing seven-field format.
- Support PGN 129025 and complete/reassembled PGN 129029 GNSS latitude/longitude as recent vessel position for wind observations.
- Do not treat incomplete 129029 fast-packet fragments or AIS target positions as the vessel's position. Existing 10-second position freshness and wind storage safeguards remain.
- No changes to existing UI, UDP receive configuration, observation schema or dependencies. Actual 129029 transport framing and onboard integration require testing.

## v0.7.4 - Raw UDP diagnostics
- Expedition Sources includes a read-only raw UDP viewer with source IP:port, UTC receipt time, packet size, capped text and hex previews, and parsed-line counts.
- UDP packet counts are independent of parsed messages. Unparsed lines are counted separately.
- Last 30 packets only, held in memory; cleared on reconfiguration. UDP bind, decoder and storage logic unchanged.
- Live Expedition hardware validation remains outstanding. No dependency changes.

# v0.7.3 — read-only NMEA 2000 PGN input
- Read-only TCP/UDP format selector: existing Expedition/NMEA 0183 text, NMEA 2000 compact candump text (29-bit ID and hex), or Digital Yacht iKonvert/NavLink2 RAW !PDGY (Base64). No gateway commands, hardware CAN access, or source writes.
- Decodes PGN 130306 wind, 129025 position, 129026 COG/SOG, 128267 depth below transducer and 127250 heading. Only a complete true-north wind frame with recent position is stored for comparison; apparent wind is kept separate. Depth uses metres; magnetic references are not relabelled as true.
- Expedition native raw PGN framing and direct iKreate replay log compatibility are not verified; existing Expedition text/log support is unchanged. Multi-frame PGNs and other envelopes are out of scope. Use one trusted local gateway feed. Verify hardware integration before onboard use.
- References: https://github.com/digitalyacht/NMEA2000-Simulator-App and https://github.com/digitalyacht/iKonvert; captured RAW envelope: https://github.com/canboat/canboat/discussions/286.

# v0.7.2 — settings, basemap coverage and rendering performance
- Retain unsaved GRIB, basemap, replay, refresh and scoring inputs across polling.
- Request and clip basemap tiles to the visible canvas without stretching the projection.
- Reuse interpolated samples for the same forecast layer and viewport, coalesce drag redraws, and keep the backing canvas allocated between same-size frames.
- Add fast paths for byte-aligned 8-, 16- and 32-bit simple GRIB2 packing; other widths and cache format are unchanged.
- Windycator and new Digital Yacht/Expedition wire formats remain pending verified source specifications and fixtures. Device acceptance and performance benchmarks are pending.

# v0.7.1 — local source selection and Expedition UDP (12 December 2026)
- GRIB picker and native folder chooser; opt-in latest-run-only folder scan.
- Read-only UDP listener added alongside TCP and log tail, preserving freshness measured from received messages.
- Fixed Expedition source-form edits being reset during status polling.
- Forecast Layers panel may be dragged, hidden and reopened; geometry is saved locally.
- Compact icon toolbar reordered for forecast/live-weather/analysis/scoring workflows, with hover titles.
- Live Expedition connection and Windows desktop dialogs remain subject to real-device acceptance tests.

# v0.7.0 — multi-forecast layers and operational display controls (4 December 2026)
- Separated Forecasts, Basemap, Log Replay and Expedition Sources into distinct windows while preserving the map-first startup.
- Added concurrent multi-GRIB mapping with per-file, per-variable and per-visualisation selections; group visibility controls hide Wind, Current/Tide/Wave or Other forecasts without deleting them.
- Added interpolated heatmap and contour surfaces, U/V-safe vector interpolation, per-layer quantitative legends and conventional 5/10/50 kn wind barbs.
- Rebuilt Fixed Point Forecast with explicit wind-speed and 0–360° true-wind-direction regions. Added draggable comparison Y-axis scaling and Auto reset.
- Added a Live Weather refresh action, renamed/copied replay to its own Log Replay window and added Expedition source readouts.
- Added a persistent Expedition data-freshness indicator using actual received messages: green ≤5 s, amber 5–30 s and stale/red after 30 s or disconnect.
- Retained the v0.6.2 `resizeFrame` cold-start fix and added v0.7.0 regression checks.
- Updated runtime/package metadata, current documentation and verification records to v0.7.0.

# v0.6.2 — map-first popup workspace and plot separation (4 December 2026)

- Replaced the persistent menu/chart split with a full-size map workspace. Forecasts/basemap, stations/refresh, live observations, analysis/scoring, Expedition inputs and the fixed-point meteogram now open on demand as draggable, resizable in-workspace windows.
- Added direct toolbar access to the scoring matrix so the ranking table and MAE/MAAE controls are visible without discovering the previous display toggle.
- Moved GRIB overlay controls to a minimisable panel at the upper-right map edge.
- Moved the A–Z live weather table to its own hideable window.
- Kept wind speed and circular true wind direction in separate stacked analysis regions and moved the fixed-point meteogram to a separate window.
- Removed the speed-error distribution plot.
- Updated runtime/package metadata, tests, release notes, AI context, requirements, decisions, architecture, test plan, user guide and verification records to v0.6.2. Automated suite: 68 passed.

# v0.6.1 — live Expedition, location scoring and layout refinement (4 December 2026)

- Added a read-only live Expedition 12.11.17 connector with TCP text-stream and sparse-log-tail modes. The connector sends no data and never opens a log for writing; disconnect/reconnect runs in a background worker.
- Live boat wind and position are stored as a moving `EXPEDITION_BOAT` observation location and use the same comparison path as fixed stations.
- Enabled 0–100 model-agreement scoring at the selected discrete location and 3, 6, 12, 24 or 48-hour window. Ranking uses only observation timestamps shared by every eligible model.
- Added user-selectable MAE and MAAE zero-score limits. Each component is `max(0, 100 × (1 − error/limit))`; agreement is the mean of available components.
- Added an Actual values / Model ranking toggle and a compact Squid X-inspired analysis presentation.
- Replaced the stretched independent longitude/latitude canvas scaling with an aspect-preserving local equirectangular transform.
- Recognises standard UK Met Office UKV GRIB2 as `UKV` when the filename identifies UKV. The supplied Expedition `grbenc01` package is encrypted and is rejected with an actionable request for a standard GRIB2 export; no decryption claim is made.
- Expanded the automated suite from 60 to 63 tests.

# Changelog

## 0.5.1 - 2 December 2026
- Removed startup and 30-second external-GRIB directory scans. Scanning is now only the explicit **Scan now** action; dashboard-first startup and cache schema 3 are preserved.
- Increased map weather labels/vectors and made them black. Corrected Hide Menu specificity so only the left pane disappears. Moved basemap/support controls to the pane bottom and isolated direction, histogram, live table and Latest delta regions.
- Made copied-log replay progressive and black, added one-minute wind-from barbs, time-based speed control, UTC jump and detailed map tooltip data.
- Replaced exact-scale/centre-only KAP tile truncation with capped, coverage-aware mixed-scale selection; broad charts draw before detail.
- Added v0.5.1 regression tests and documentation. 60/60 automated tests pass; full KAP/GRIB and Windows laptop checks remain explicit.
## 0.5.0 - 2 December 2026
- Added persistent read-only Expedition copied-log replay: sparse-row parsing, track/wind history, UTC start selection, restart restoration, source SHA-256 immutability proof and explicit ground-wind methods/assumptions/missing inputs. No live Expedition, NavLink or instrument access.
- Reduced decoded GRIB value overhead with float32 arrays; reused identical fingerprints in memory; avoided duplicate upload decode; added cold/disk/memory-cache timings and current/peak process memory to status/diagnostics.
- Serialized SQLite/settings access plus GRIB scan and basemap-index operations after v0.4.2 AMD64 reports showed cross-endpoint `InterfaceError`. Added typed null fallback. This mitigates the concurrency hypothesis without claiming the reports prove root cause.
- Added bounded retry for Windows atomic replacement while preserving the previous destination on failure; retained separate last-usable-copy behavior for failed monitored replacements.
- Persisted per-KAP signatures and reused unchanged metadata across launches. Corrected index counts and added viewport-selected tile bounds, visible/selected/truncated counts and sampled coverage gaps; changed capped selection from lexical names to viewport-centre proximity.
- Reworked the UI into one left menu pane. Added compact model-coloured GRIB groups split into wind/marine/other, per-GRIB variable/style menus with unavailable states, fresh station wind arrows, circular TWD plot, speed-error histogram and MAE/MAAE tooltips. Score/ranking stays disabled.
- Added Stage 5/concurrency/index/UI/replacement tests. 55/55 tests pass. Real nine-GRIB/full-KAP timing, actual Windows sharing-lock reproduction, affected Isle-of-Wight viewport and ARM64 acceptance remain laptop-only.

## 0.4.2 - 2 December 2026
- Open the loopback dashboard before retained-GRIB restore, monitored-folder scan and KAP indexing. Added task/filename/progress status, background restore, bounded four-worker I/O hashing, a 30-second folder monitor, SHA-256 keyed decoded-GRIB cache and persisted KAP metadata index. CPU decoding remains serial pending the target-laptop benchmark helper.
- Added independent same-time mean wind, gust, pressure, temperature, supported wave and current overlays; arrow/barb and contour controls; pointer values; and fixed-point meteograms. Missing gust returns unavailable at the selected valid time and never changes it.
- Added model/run history, latest-run-per-model selection, nine map presets, persisted nautical/metric units and UTC/UK/computer-local display settings. Existing file/batch toggles and day/night mode remain.
- Excluded 0% usable-coverage runs from plots, legends and comparison evidence while retaining inventory/history, with outside-grid and no-usable-match reasons. Added station deltas to model evidence.
- Separated collapsible station selection from an A–Z live-observations table beside the plot, and made the complete left forecast pane collapsible. Progressive KAP requests load only visible, zoom-appropriate tiles and retain Natural Earth offline fallback and weather-analysis-only wording.
- Added separate reliability and Stage 4B suites. 47/47 tests pass. No Stage 5 replay, Expedition integration, scoring/ranking, blending/export, UKV or GRIB1 was added.

## 0.4.1 - 2 December 2026
- Added Select all charts for external KAP folders: calibrated coverage indexing, analysis-area intersection, automatic crop, zoom-scale selection, skipped-tile diagnostics, attribution, offline Natural Earth fallback and non-navigation wording. Originals remain external.
- Added SHA-256 same-name replacement detection, per-file scan outcomes, retained prior usable backup on failed replacement, persistent import batches, separately labelled UTC model run/valid times, and non-destructive persistent file/batch include controls.
- Verified six actual revised GRIBs: AROME 413/413, ARPEGE 719/719, ECMWF 384/384, ICON-EU 650/650, MFWAM-AROME 378/378 and Copernicus IBI 480/480. Corrected filename refinement for centre-84 AROME and centre-255 Copernicus IBI. No supplied file reproduced a decode failure.
- Preserved the corrected seven-station v0.4.0 baseline. Added Cork EICK, Guernsey EGJB, Jersey EGJJ and St Mary's EGHE via Aviation Weather Center METAR, plus licensed Met Éireann Valentia Observatory and Roches Point JSON observations with local-time-to-UTC conversion and not-quality-controlled labelling.
- Added station region/provider/type grouping, search, freshness/type/variable filters, persisted view state, explicit live/stale/no-recent-data/disabled/feed-error states, collapsible panels and a compact freshness summary. Filtering does not change collection.
- Simplified comparison legend labels to model plus UTC run, with collision-only qualifiers and details separately. Added true-north wind-from matching, signed circular direction error and MAAE while retaining speed matches excluded from direction for calm, variable or missing direction. Scoring/ranking remains disabled.
- Bramblemet, Chimet, Sotonmet, Cambermet, Emsmet and WeatherFile station-data access remain awaiting permission. AuraWind, Windycator and Netweather were used only to identify candidates; no public-map scraping or paid access was added. No exact supported Met Office marine endpoint/caching grant was verified.
- Added v0.4.1 regression and verification records and updated all existing AI context, known issues, architecture, requirements, decisions, sample findings, test plan and user guide records affected by the revision.

## 0.4.0 - 2 December 2026 (Stage 4A)
- Added the first permitted Solent-area feed through the documented NOAA Aviation Weather Center METAR API: Southampton Airport (EGHI) and Bournemouth Airport (EGHH). Requests are credential-free, bounded to 48 hours and isolated by station; UTC timestamps, knots, hPa and degrees Celsius are cached through the existing provider-neutral path. No public station map is scraped and no paid access is used.
- Added dependency-free BSB/KAP header, palette and run-length decoding. External `.kap` charts are selected from the configured `ref files\basemap` tree, calibrated from their REF/KNP metadata, decoded to a browser PNG in the local state cache, and Mercator-reprojected in horizontal strips while drawing. Original charts remain outside Git; Natural Earth remains the offline fallback; attribution and the non-navigation warning are visible.
- Verified the actual Channel and Northern Atlantic OpenSeaMap packages: 713 and 782 KAP files respectively plus one `info.txt` in each. Decoded representative Solent charts at zoom levels 10, 12 and 14.
- Verified the four new external GRIB2 files: ARPEGE 719/719 fields, ECMWF 384/384, ICON-EU 650/650 and MFWAM-AROME 378/378, all without decode warnings. Added model identification and parameter names for precipitation, cloud and the supplied wave fields, and accelerated simple-packing decoding.
- Added Stage 4A tests for METAR parsing/URL limits, KAP calibration/RLE/PNG output, path traversal protection and in-place external-chart handling. Stage 4B mean-wind/gust overlay controls and live Expedition work remain out of scope.

## 0.1.2 — 1 December 2026

- Added mouse-wheel/button zoom, pointer-drag pan and a reset control to the bundled offline canvas map.
- Added selectable forecast cards and clickable coverage outlines; the selected coverage is filled and highlighted independently of the other loaded files.
- Added **Fit selected** to frame the selected forecast while retaining the offline coastline and buoy overlays.
- Added previous, next, play and slider controls over the selected forecast's decoded valid times.
- Added a bounded local forecast-map endpoint that returns decoded grid values for the selected file and time. Matching U/V fields render as wind vectors in knots; forecasts without a wind pair render a decoded scalar field with its native units.
- Kept the 0.1.1 Marine Institute per-buoy refresh, partial-failure handling and cached/offline observations unchanged, and retained the station comparison chart above the same local data paths.
- Added wind/scalar map-layer unit tests plus sample checks for the first, middle and last valid times in AROME, ICON-D2 and Copernicus NWS.

## 0.1.1 — 1 December 2026

- Corrected Marine Institute IWBNetwork ERDDAP URL encoding so quoted station values and time comparison operators are percent-encoded.
- Made M2, M3 and M5 requests independent; successful stations are stored even if another station fails, while existing cached rows are never deleted.
- Added per-station diagnostics with HTTP status, query URL and a whitespace-normalised upstream error excerpt capped at 512 characters.
- Added separate success, partial and total-failure refresh states in the local API and station-status UI.
- Added tests for encoded request URLs, partial station failure and total-failure cache retention.

## 0.1.0 — 30 November 2026

- Created the first local application milestone in the existing repository.
- Added dependency-free GRIB2 inventory and decoding for regular lat/lon data using templates 5.0, 5.3 and 5.4.
- Verified all 89 AROME fields, 91 ICON-D2 fields and 80 Copernicus NWS fields in the supplied samples decode without errors.
- Added offline Natural Earth map, forecast extents and observation markers.
- Added Marine Institute IWBNetwork ERDDAP connector and SQLite cache.
- Added station forecast-versus-observed wind chart and 3/6/12/24/48-hour views.
- Added day/night UI, diagnostics, folder scan, session settings, explicit shutdown, tests and Windows ARM64 scripts.
- Recorded the supplied Expedition copy format without enabling boat integration.


## 0.2.0 — 1 December 2026
- Generalised observation refresh across independently isolated providers and stations while preserving the working Marine Institute M2/M3/M5 connector and cache-retention behaviour.
- Added NOAA NDBC standard-meteorological ingestion for UK Met Office Channel Lightship 62103 and Sevenstones Lightship 62107, with metre-per-second to knot conversion and wave/sea-temperature fields.
- Added provider/station controls, source-specific freshness thresholds, current/stale/missing/suspect/failed/disabled states and explicit exclusion reasons. Disabling a station retains its history.
- Added an observation summary for wind, gust, pressure, air temperature, wave height and wave period when supplied.
- Migrated existing SQLite databases in place; existing observations remain available offline.
- Kept the default five-minute refresh selectable and applied changes to the next collection cycle.
- Added malformed-row, provider-isolation, migration, freshness and disable/cache-retention tests.
- Assessed official OpenSeaMap offline folios first. No current, package-specific Solent/Channel/Irish Sea download could be verified and safely rendered in the existing canvas, so no public tiles were bulk-fetched and the bundled Natural Earth basemap remains the active offline fallback.
- Recorded mean wind versus gust layer selection for Stage 4 (v0.4.0); it is not silently treated as a valid timestep change.


## 0.3.0 - 1 December 2026
- Added the Stage 3 comparison evidence layer with forecast model/run/file identity, actual observation timestamps, UTC window bounds, unit-normalised wind-speed errors, signed bias, MAE, RMSE, sample counts, coverage and explicit exclusions.
- Fixed selected-station windows by casting SQLite timestamps numerically and making the chosen 3/6/12/24/48-hour range the chart domain.
- Added adaptive UTC date/time ticks based on the selected window and rendered chart width; chart ticks and plotted observations redraw together when the window or panel width changes.
- Added draggable left/right panel and map/chart splitters, persistent layout sizes and responsive viewport scaling.
- Added optional in-place external PNG/JPEG/WebP basemap scanning, selection, geographic bounds and draw-time cropping, while retaining the Natural Earth fallback and a non-navigation warning. No imagery is copied into the repository.
- Updated PowerShell and CMD launchers to use `python -m nightjar_weather` with repository `src` on `PYTHONPATH`.
- Added a worked G2 scoring proposal. The 0-100 score and ranking remain disabled.
- Recorded Bryn's confirmation that all Stage 2 acceptance checks passed except Expedition non-interference. Marked Stage 2 complete, mapped “seven sisters” to configured 62107 **Sevenstones Lightship**, and explicitly deferred (not passed) the Expedition check to a later version because Expedition is currently inaccessible. The deferral does not block Stage 3.

## 0.4.0 startup recovery - 2 December 2026
- Prevented a stale saved `grib_folder` from raising out of `Application.__init__` and terminating the process before the browser UI starts.
- Kept the last successfully validated external GRIB directory in SQLite and automatically rescanned it on restart.
- Added explicit status for an absent, moved or unavailable watched folder and an in-UI replacement-path prompt. A valid replacement is validated before it replaces the saved value; the old repository folder does not need to be recreated.
- Preserved imported forecasts, cached observations, settings, reports and basemap data through the recovery path.
- Added startup-without-folder, stale-folder loopback-server/cache-retention and valid-external-folder restart regressions. The complete suite now contains 30 tests.
