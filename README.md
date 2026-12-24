# Nightjar Weather Comparison

Local-first browser application for importing GRIB2 forecasts, caching permitted marine observations, showing both on an offline map, and comparing forecast wind with measured wind at a selected station.

This is **v0.7.9**. It is read-only toward Expedition and opens with the map as the main workspace. It reads standard GRIB2 files, downloads Met Office UKV on request and compares forecasts with observations. Blended or exported GRIBs, routing validation, GRIB1 and protected `.gre` files are not supported. Weather analysis only; not for navigation.

Install the requirements once with `python -m pip install -r requirements.txt`. The app also runs without them, but decoding is much slower and the UKV download is unavailable. See `CHANGELOG.md` for changes and `Known_Issues.md` for outstanding items.

## What works in v0.7.1

The 0.7.1 intermediate release adds a system file picker for manual GRIB imports, a local-machine folder chooser for GRIBs/basemaps, a latest-run-per-model option for explicit folder scans, a receive-only UDP Expedition source mode, persistent unsaved Expedition source inputs, a movable/hideable Forecast Layers panel, and compact symbol shortcuts with tooltips. Onboard Expedition validation and Windows display checks remain outstanding.

- Multiple forecast files/models can be mapped together. Each selected file has independent variable and visualisation checkboxes, so heatmap, contours, arrows and 5 kn wind barbs can be combined.
- Heatmaps and contours interpolate the displayed surface between native GRIB nodes. Vector heatmaps interpolate U/V components before deriving speed.
- Forecast groups can be hidden, map legends show quantitative ranges and units, and Basemap is a separate window.
- Fixed Point Forecast explicitly separates wind speed from a 0–360° true-wind-direction plot. Comparison Y-axis scaling is draggable with an Auto reset.
- Live Weather has its own refresh action. Log Replay is independent from Expedition Sources.
- Expedition Sources shows TWD, TWD Gust, TWS, TWS Gust, current rate and current set when supplied. The top freshness indicator is based on the last actual message: green through 5 s, amber through 30 s, then red/stale. Missing values remain `—`.

- Map-first startup: forecasts, stations, live data, analysis/scoring, Expedition inputs and the fixed-point meteogram open only when selected as draggable, resizable windows over the map.
- A directly labelled **Scoring matrix** action opens the common-overlap ranking table and its user-adjustable MAE/MAAE limits.
- GRIB overlay controls are docked at the upper-right map edge and can be minimised. The live weather table has its own hideable window.
- Wind speed and true wind direction occupy separate stacked analysis regions. The fixed-point meteogram has a separate window, and the confusing speed-error distribution plot has been removed.
- Receive-only live Expedition input through a configured TCP text stream, or a read-only tail of the known sparse CSV log. Live boat wind and position become a selectable comparison location.
- 0–100 agreement ranking at each selected station or the live boat over 3, 6, 12, 24 or 48 hours, using only observation timestamps shared by every eligible model.
- User-adjustable MAE and MAAE zero-score limits, component scores, common sample count and an Actual values / Model ranking toggle.
- Aspect-preserving map geometry and a denser Squid X-inspired control hierarchy.
- Standard centre-74 UKV GRIB2 is labelled UKV. Encrypted Expedition `grbenc01` files are identified with an explicit standard-GRIB2 export instruction.

## Retained from v0.5.1

- Read-only copied Expedition `logfile.csv` replay with persistent SHA-256-keyed indexing, track and wind history, UTC start selection and restart restoration. Ground-relative wind is derived only from complete logged vector inputs and always shows method, assumptions or missing inputs.
- Packed float32 GRIB fields, in-process content reuse, single-decode upload validation, current/peak memory diagnostics and cold/disk/memory-cache timings reduce and expose GRIB cost.
- Unchanged KAP chart metadata is reused across launches. Viewport responses expose selected tile bounds, scale, truncation and sampled gaps so a real coverage gap can be separated from indexing/selection/rendering failure.
- Forecast, basemap, replay, station and refresh controls are retained in task-specific popup windows. GRIB rows remain compact, separated by wind/marine/other, grouped and coloured by model, and sorted by import time.
- Per-GRIB variable/style menus disable unavailable variables without moving valid time. Fresh station wind is plotted on the map. Circular TWD comparison and MAE/MAAE tooltips are retained; the speed-error histogram is removed in v0.6.2.
- SQLite/settings operations, GRIB scans and basemap indexing are serialized to address the cross-request concurrency hypothesis from the v0.4.2 AMD64 diagnostics. Windows replacement uses bounded retry and retains the previous usable destination on failure.

## Retained from v0.4.2


- Opens the local dashboard before restoring retained GRIBs or indexing external charts. The configured external GRIB directory is never enumerated automatically; only **Scan now** starts a directory scan. Live task text includes the operation, filename and measured progress while the threaded HTTP service remains responsive.
- Reuses unchanged SHA-256-keyed decoded GRIB caches and a persisted external-chart index. A manual scan still detects same-name replacements. File hashing uses at most four I/O workers; CPU decoding remains serial pending the supplied target-laptop benchmark.
- Independent mean-wind, gust, pressure, temperature, supported wave and supported current overlays share one authoritative valid time. A missing gust is reported at that time and never moves the timeline. Arrow/barb, contour, pointer-value and fixed-point meteogram views are available.
- Model/run history, latest-run-per-model selection, existing file/batch toggles, nine map presets, day/night mode, nautical/metric units and UTC/UK/computer-local time display persist between restarts.
- Runs with 0% usable comparison coverage stay in inventory but are omitted from plots, legends and comparison tables with separate outside-grid/no-usable-match reasons. Station selection and the A–Z live table now open as independent hideable windows over the map.
- Imports GRIB2 files by drag-and-drop and scans a saved external folder without blocking startup when that folder moves.
- Detects same-name GRIB replacements by SHA-256, reports each scan result, groups files by import batch, shows UTC model run separately from valid time, and persistently includes/excludes files or batches without deletion. A failed replacement retains and labels the prior usable local-state copy.
- Decoder for regular latitude/longitude grids using GRIB2 packing templates 5.0, 5.2, 5.3 and 5.4.
- Tested against the supplied AROME, ICON-D2 and Copernicus NWS samples; unsupported inputs report a specific error.
- Offline Natural Earth fallback plus calibrated external KAP charts. **Select all charts** indexes coverage, uses intersecting tiles at zoom-appropriate detail, crops to the analysis area and reports skipped tiles. Originals remain outside Git.
- Valid-time previous/next/play/slider controls that draw decoded U/V wind vectors or scalar field values for the selected forecast and time.
- Thirteen configured stations: the seven verified v0.4.0 stations plus Cork, Guernsey, Jersey and St Mary's airports and licensed Met Éireann Valentia Observatory and Roches Point observations.
- SQLite observation cache; the app remains usable when the feed or internet is unavailable.
- Persistent station grouping/search/filters and explicit live, stale/cached, no-recent-data, disabled and feed-error states without losing cache.
- Wind-speed and true-north wind-from comparison evidence for 3, 6, 12, 24 or 48 hours, including signed circular direction error and mean absolute angular error. Calm, variable and missing direction are excluded with reasons while valid speed matches remain.
- Day/night modes, session settings, local diagnostics and explicit complete shutdown.
- Localhost-only service; no telemetry, cloud storage or credentials.

## Target computer

Microsoft Surface Pro 12-inch (1st Edition), Qualcomm Snapdragon, ARM64, Windows 11 Home build 26200, approximately 16 GB RAM. The code uses Python's standard library plus NumPy and h5py, which both publish Windows ARM64 packages, avoiding native GRIB dependencies that may be unavailable on Windows ARM64.

## Install on the Surface

1. Install **Python 3.12 or later for Windows ARM64** from python.org and ensure the `python` command is available in PowerShell.
2. Open PowerShell in this repository folder.
3. Run:

   ```powershell
   Set-ExecutionPolicy -Scope Process Bypass
   .\install.ps1
   ```

4. Start the app with:

   ```powershell
   .\run-installed.ps1
   ```

The browser opens at `http://127.0.0.1:8765`. Use **Stop app** before closing. Closing or reloading the app page also sends a best-effort shutdown request. The reliable shutdown path is the red button or `Ctrl+C` in the PowerShell window.

For development without installation, run `run.ps1`; it places `src` on `PYTHONPATH`.

## First use

1. Drag the supplied AROME or ICON-D2 file onto **Import forecast files**.
2. Click **Refresh** in Station status. If online, M2/M3/M5, Channel Lightship 62103 and Sevenstones Lightship 62107 records are cached. If not, an offline warning appears and prior cache is retained.
3. Click a station marker or station card to open the wind comparison.
4. Optionally enter a local GRIB folder path and click **Scan now**. The path is remembered, but the directory is scanned only when this button is selected.
5. Under **Copied boat-log replay**, select the copied `logfile.csv` path and a UTC start time. The source remains read-only and the replay selection is restored on restart.
6. Use **Save diagnostic** if something fails. Reports remain under `%LOCALAPPDATA%\NightjarWeather\reports`.

## Tests

```powershell
$env:PYTHONPATH = "$PWD\src"
python -m unittest discover -s tests -v
```

To re-run the supplied-file integration check without copying private data into Git:

```powershell
$env:NIGHTJAR_SAMPLE_DIR = "C:\path\to\supplied\samples"
python scripts\verify_supplied_samples.py
```

## Data and safety

- Imported copies and the SQLite cache are stored under `%LOCALAPPDATA%\NightjarWeather` by default and are ignored by Git.
- The service binds to `127.0.0.1` only.
- It never connects to or modifies live Expedition, NavLink or instruments. Stage 5 opens only an explicitly selected copied `logfile.csv` for reading and stores a separate local replay index.
- Observation rows are labelled by provider and timestamp. No score or model ranking is calculated before the scoring method is approved.
- This is an advisory comparison tool, not a navigation, warning or routing system.

See `docs/USER_GUIDE.md`, `docs/ARCHITECTURE.md`, `docs/REQUIREMENTS.md` and `docs/TEST_PLAN.md` for detail.


## Version 0.2.0 — observation coverage and station management

The observation panel now lists every configured provider/station, location, available variables, last update, source-specific age state and reason for exclusion. A station can be disabled without deleting cached history. Refreshes use the existing Marine Institute M2/M3/M5 feed plus NOAA NDBC's public standard-meteorological files for UK Met Office Channel Lightship 62103 and Sevenstones Lightship 62107. Each request is isolated, so one failure does not stop other stations or offline cached use.

NDBC wind and gust are converted from m/s to knots. Pressure is hPa, temperature is Celsius, wave height is metres and wave period is seconds. The default refresh remains five minutes and is selectable from 1–120 minutes.

### Basemap status
Official OpenSeaMap offline packages were reviewed first. Nightjar did not bulk-fetch public map tiles. The official catalogue describes downloadable KAP/WCI/PNG/JPR/CAL folios, but this delivery could not verify a current package with complete required-area coverage, package-specific reuse notices and a format/projection that the local canvas can safely align. The bundled Natural Earth coastline remains the selectable operational fallback for offline weather analysis. OpenSeaMap package integration remains an explicit 0.2.x follow-up once an exact official package is verified; Nightjar is not a navigation application.

### Known forecast-layer issue
Mean wind and gust must be selectable overlays at the same valid time. That layer selector is scheduled for Stage 4 / v0.4.0 with the other analysis-interface layers; 0.2.0 does not mislabel the existing scalar fallback as the finished behaviour.


## Version 0.3.0 - Stage 3 evidence build

- The comparison endpoint now identifies each forecast model, run and file; matches eligible observations by actual UTC timestamp and station location; rejects out-of-coverage/out-of-valid-time samples; applies a 90-minute nearest-valid-time limit; and reports signed wind-speed error, absolute error, bias, MAE, RMSE, sample count, coverage and exclusion reasons.
- The observation chart uses the selected 3/6/12/24/48-hour UTC window as its x-axis domain. Date/time ticks are generated from the actual observation timestamps, adapt to chart width and time span, and are redrawn when the panel or browser is resized. The axis and tooltips state UTC explicitly.
- The left and right panels and the map/chart split have draggable resize handles. Sizes persist in browser local storage; the layout scales to the viewport and stacks at narrow widths.
- An optional external PNG/JPEG/WebP basemap can be scanned from a user-selected folder, selected and assigned west/south/east/north geographic bounds. It is served in place and cropped while drawing; it is never copied into Git or the app state directory. The app automatically looks for `ref files\basemap` beside the `Github` folder when launched from the repository. Natural Earth remains the offline fallback. External imagery is labelled **weather analysis only - not for navigation**.
- `run.ps1` now follows the owner's tested repository-folder command: `$env:PYTHONPATH = Join-Path $PWD 'src'` followed by `python -m nightjar_weather`. `run.cmd` delegates to that launcher.
- The 0-100 score and ranking are not implemented or enabled. See `docs/STAGE3_SCORING_PROPOSAL.md` for the G2 review package.

### Stage 2 acceptance status

**Stage 2 is complete.** Bryn confirmed that all Stage 2 acceptance checks passed except the Expedition non-interference check. That check is explicitly deferred to a later version because Bryn cannot currently access Expedition; it is **not passed**, and the documented deferral does not block Stage 3. Live readings were confirmed for Channel Lightship and the station described as “seven sisters”. The configured second station is **62107 Sevenstones Lightship**; the confirmation is recorded against that identity, not a station named Seven Sisters. Automated provider, isolation, migration, freshness, cache-retention and Stage 2 regression tests also pass.

Verification results and the Stage 2 closure/Expedition deferral are recorded in `STAGE3_VERIFICATION.md`.


## Version 0.4.0 - Stage 4A stations, current GRIB2 and KAP basemaps

- The first permitted Solent-area source is the documented NOAA Aviation Weather Center METAR API. Southampton Airport (EGHI) and Bournemouth Airport (EGHH) refresh independently and use the same cache, status, disable/re-enable and comparison paths as the existing stations.
- The external basemap selector now includes `.kap`. Nightjar reads BSB calibration and palette metadata from the selected chart, keeps the source outside Git, generates a browser PNG only in local app state, and reprojects Mercator rows onto the existing longitude/latitude canvas. Natural Earth remains the fallback. Attribution and **weather analysis only - not for navigation** remain visible.
- The actual new ARPEGE, ECMWF, ICON-EU and MFWAM-AROME GRIB2 files in `ref files` decode and render. They remain outside Git. Stage 4A does not add the Stage 4B mean-wind/gust overlay switches, scoring, a public-map scraper, paid access, or live Expedition work.
- Exact asset and verification evidence is in `STAGE4A_VERIFICATION.md`.

### v0.4.0 startup recovery for moved GRIB folders

The watched GRIB directory is a user-selected external location. Nightjar saves it only after the directory can be opened and reuses it on later launches. If no directory is configured, or the saved directory has been moved, removed, disconnected or is otherwise unavailable, the local server and browser UI now start normally. The forecast panel displays a replacement-path prompt; enter the new path and choose **Use folder**. The missing directory does not need to be recreated. Imported forecasts, observation history, settings, basemap cache and other local application data remain in the existing state directory.

## Version 0.4.1 - reliability, selection and direction comparison

- **Basemap:** external folders can be indexed as a calibrated KAP collection. The app selects only tiles intersecting the saved analysis bounds, chooses the nearest available chart scale as the map zoom changes, crops drawing at the viewport, shows skipped-tile reasons and retains attribution, Natural Earth fallback and the weather-analysis-only warning. Source charts remain outside Git.
- **GRIB lifecycle:** SHA-256 fingerprints prevent stale decoded reuse after same-name replacement. Scan results are visible per file. A failed replacement keeps the preceding verified copy under local app state and labels it. The actual six revised files in `ref files` decoded; see `V041_VERIFICATION.md`. Because none reproduced a decode failure, an exact failing filename and observed behaviour is still needed if Bryn sees a different failure.
- **Forecast selection:** files are grouped by persisted import batch. “Imported at” is used when no authoritative download timestamp exists. UTC model run and forecast valid range are separate. File and batch inclusion persists and affects maps/comparisons without deleting source files.
- **Stations:** the original seven remain configured and enabled by default. Added EICK Cork, EGJB Guernsey, EGJJ Jersey and EGHE St Mary's through the same documented worldwide Aviation Weather Center METAR API, plus Valentia Observatory and Roches Point through Met Éireann's licensed JSON observations. Station view grouping, search and filters persist independently of collection settings.
- **Comparison:** legend labels are model plus UTC run, with filename/batch details in tooltips and filename qualification only on a collision. Direction evidence is meteorological true-north wind-from; signed error is circular in `[-180°, 180°]` and MAAE is reported separately. Calm, variable and missing direction do not remove valid speed evidence. Scoring/ranking remains off.

### Additional-station decision record

| Candidate | v0.4.1 result | Reason |
|---|---|---|
| Bramblemet | Awaiting permission | The original Solentmet site and archives are identifiable, but no documented machine feed and local-cache reuse permission was verified. The public page is not scraped. |
| Chimet | Awaiting permission | The original Chichester Bar site is identifiable, but no documented machine feed and local-cache reuse permission was verified. The public page is not scraped. |
| Sotonmet, Cambermet and Emsmet | Awaiting permission | Identified as related original Solentmet sites; no supported machine interface and caching permission were verified. |
| WeatherFile Solent locations | Awaiting permission | The site exposes user CSV downloads, but automated access/local-caching rights for station data were not verified. The separately documented WeatherFiles API serves forecast GRIBs, not these observations. |
| AuraWind-listed Solent sites | No suitable feed verified | AuraWind is an aggregated live map with subscription features; no original-provider feed/cache grant was established, so no map scraping is used. |
| Windycator / Netweather candidates | No suitable feed verified | They are discovery/aggregation views, not permission to copy. No supported original feed with caching rights was established for an additional site. |
| Met Office marine shortlist | No suitable feed verified | No exact, supported observation endpoint and caching terms for the shortlisted stations were confirmed in this revision. Existing NDBC-hosted 62103/62107 remain. |
| Valentia Observatory | Added | Met Éireann JSON endpoint; dataset is CC BY 4.0, hourly, not quality controlled, converted from Irish local civil time to UTC and cached with attribution. |
| Roches Point | Added | Same licensed Met Éireann path and safeguards as Valentia. |
| Cork Airport (EICK) | Added | Documented worldwide Aviation Weather Center METAR machine API; bounded per-station requests and local observation cache. |
| Guernsey Airport (EGJB) | Added | Same supported METAR path. |
| Jersey Airport (EGJJ) | Added | Same supported METAR path. |
| St Mary's, Isles of Scilly (EGHE) | Added | Same supported METAR path. |

## v0.5.1 refinements

- External GRIB directory scans are user-triggered only. A scan enumerates the directory, opens candidate headers, computes a full SHA-256 for every GRIB (up to four concurrent I/O workers), then restores a cache or decodes and backs up changed content serially. Large files, cloud hydration, antivirus and cold storage can therefore make a scan slow. This is confirmed code behaviour; the supplied diagnostics do not prove why the reported GRIBs reloaded. Keeping cache schema 3 means the v0.5.1 version change alone does not invalidate a valid v0.5.0 cache.
- Map weather labels and vector arrows are larger and black. Hide Menu now has an explicit one-column map/comparison layout. External basemap and Supported in this build are at the bottom of the left pane.
- True wind direction and the speed histogram have independent full-width flow regions below the speed/live-table region. Latest delta explanatory text is in its own note below the evidence table.
- Replay draws only the elapsed track in black. Black ground-wind barbs are sampled at one-minute intervals; each shaft extends from the logged position toward the meteorological wind-from bearing. Replay supports 1×–900× time-based speed, UTC jump and detailed map tooltip data.
- Basemap selection now greedily covers viewport samples across adjacent chart scales before filling spare slots. This fixes the exact-scale omission class and is regression-tested with adjacent different-scale tiles; the user's east-of-Isle-of-Wight KAP library and browser render still require laptop verification.

Automated evidence is recorded in `V051_VERIFICATION.md`.
