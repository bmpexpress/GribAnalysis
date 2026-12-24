# v0.7.9 architecture delta
- New module `chart_tiles.py`: queue and helper processes for chart tiles. `GET /api/basemap-tile` answers 202 while a chart is being prepared, and the page asks again.
- New endpoints: `GET /api/boat-track?hours=` and `POST /api/page-closed`. `POST /api/ukv` accepts `bounds`. `GET /api/overall-agreement` also returns `boat`.
- New table `boat_track`: at most one position every 10 seconds, and only when it changes. Older positions come from stored boat readings.
- `ukv.py` reads files through HTTP range requests (`RemoteFile`): the index, then only the HDF5 chunks that cover the area.

# v0.7.8 architecture delta
- New endpoints: `GET /api/basemap-tile`, `GET /api/overall-agreement`, `POST /api/grib/remove`. New setting: `station_updates_enabled`.
- New page modules: `basemap_tiles.js` and `point_chart.js`.
- Chart tiles are made on first use, one chart at a time, and kept in `basemap-cache`. The whole-chart image made by earlier versions is deleted when its tiles are ready.

# v0.7.7 architecture delta
- Scan reads headers only; one background worker decodes and writes `grib-cache/v4-*.njwx`; the map, comparison and meteogram read single fields through a shared 256 MB memory cache.
- The browser asks for the visible part of a forecast as a grid and draws heatmap, contours and arrows from it (`web/field_render.js`).
- `ukv.py` downloads and regrids UKV, then enters the same cache and inventory as a GRIB file.

# v0.7.0 architecture delta
- Client state separates included GRIBs from mapped GRIBs and group visibility.
- A primary forecast owns the timeline; each mapped forecast uses its nearest available valid time without mutating that timeline.
- Surface rendering uses inverse-distance interpolation. Vector heatmaps interpolate U/V first; direction degrees are never interpolated.
- Expedition public status exposes only received source values and `last_message_at`; the UI computes freshness continuously.

# Historical v0.6.2 architecture delta

- The browser workspace has one permanent full-size map surface. Functional groups are six independent `.app-window` dialogs opened on demand; each is draggable, CSS-resizable, bounded to the workspace and closed by default.
- Window geometry is browser-local UI state. It is not written to the application database and does not change forecast, observation or Expedition state.
- GRIB overlay controls remain map-local but are edge-docked and minimisable. The live observation table and fixed-point meteogram are separate windows.
- Comparison rendering keeps wind speed and circular direction in independent flow regions. The speed-error histogram renderer and markup were removed.
- The canvas continues to use one aspect-preserving geographic transform and redraws after window, browser or map changes.

# v0.6.1 architecture delta

- `live_expedition.py` owns one background receive worker. Modes are off, TCP client and read-only sparse CSV tail. Parsed records are normalised to `Observation` and persisted in SQLite; the web UI polls status through the existing local server.
- The comparison service computes full actual-error evidence first, then builds a ranking subset from the intersection of matched observation timestamps across eligible models. This prevents unequal sample sets from influencing rank.
- Scoring limits are request parameters, not global scientific constants. They are bounded server-side and returned with the formula and common-sample count.
- Canvas projection uses one scale for longitude (adjusted by cosine of mid-latitude) and latitude, centered within the available rectangle.
- Encrypted Expedition GRIB packages are detected before GRIB parsing. Standard UKV GRIB2 continues through the dependency-free GRIB2 decoder.

# Architecture

## Why this stack

The target is Windows 11 ARM64 and native GRIB libraries were the largest compatibility risk. Milestone one therefore uses CPython's standard library only: no ecCodes, native wheels, Node modules or external database server. The local UI is a normal browser page served only on loopback.

## Components

| Component | File | Responsibility |
|---|---|---|
| Local server | `server.py` | Lifecycle, localhost API, static UI, imports, collection scheduling and diagnostics |
| GRIB2 decoder | `grib2.py` | Framing, metadata, regular-grid coordinates, templates 5.0/5.3/5.4 and nearest-grid lookup |
| Observation provider | `providers.py` | Marine Institute ERDDAP fetch and CSV normalisation |
| Persistence | `storage.py` | SQLite observations and settings |
| Expedition inspector | `expedition_log.py` | Read-only validation of an explicit copied sparse CSV; not used by the running app |
| Interface | `web/*` | Offline canvas map, inventory, station status and SVG time series |

## Data flow

1. A file upload or folder scan calls the GRIB reader. Metadata and decoded fields are held in memory; imported upload copies remain in the local state directory.
2. The provider fetches observations while online. Normalised rows are upserted into SQLite by `(provider, station, observed time)`.
3. Selecting a station asks the server for cached observations. For each loaded model, the nearest valid-time U/V fields and nearest grid point are converted to meteorological direction and knots.
4. The browser plots observations and forecasts. No accuracy score is generated.

## Storage and lifecycle

`%LOCALAPPDATA%\NightjarWeather` contains `nightjar.db`, `imports` and `reports`. Closing/reloading the UI sends a shutdown beacon, and the Stop app button requests shutdown and confirms it. Because abrupt browser/OS termination can prevent a beacon, the button or console `Ctrl+C` is the definitive stop path. A dedicated desktop shell can be considered later if window-close semantics must be guaranteed by the operating system.

## Security boundaries

The server rejects non-loopback bind requests, imposes a 256 MB upload limit, strips directory components from uploaded names and serves static files only from the packaged web directory. There is no CORS enablement, telemetry, credential store or inbound network listener.

## Observation connector failure isolation (0.1.1)

`providers.py` builds and executes one encoded ERDDAP request per buoy and returns a result object for every station. The result includes successful rows or bounded failure diagnostics. `server.py` commits the combined successful rows, retains all earlier cache entries, and exposes one of three outcomes: `success`, `partial` or `total_failure`. This keeps provider transport concerns separate from persistence and prevents one rejected buoy request from aborting the remaining refresh.

## Interactive forecast map data flow (0.1.2)

1. `file_summary` exposes a stable local forecast identifier and the decoded, plottable valid-time list. The browser does not manufacture intermediate times.
2. Selection of a forecast and valid time calls the loopback-only `/api/forecast-map` endpoint. `GribFile.map_layer` resolves the nearest decoded valid time, prefers matching U/V fields on the same grid and level, and otherwise chooses a decoded scalar field.
3. The response is deterministically sub-sampled to at most 900 finite grid points. Wind responses contain U/V components, meteorological direction and speed in knots; scalar responses retain the field's decoded units.
4. The browser draws those values on the existing offline canvas, then draws all forecast extents and cached station markers above the field layer. Pan, zoom, reset and fit operations are client-side coordinate transformations and require no network access.

This path is separate from the provider and SQLite paths. It neither refreshes nor modifies observations, and it does not change the station comparison algorithm.


## 0.2.0 observation architecture
- `providers.py` owns a provider-neutral station catalogue, canonical units and independent station results. Provider adapters currently cover Marine Institute ERDDAP and NOAA NDBC realtime2 standard meteorological text.
- `storage.py` migrates existing databases in place and adds sea temperature, wave height and wave period. Inserts name columns explicitly so old and migrated databases remain safe.
- `server.py` computes source-specific freshness and current/stale/missing/suspect/failed/disabled status from catalogue metadata, the latest cached row and the latest request result.
- The browser reads the status catalogue, changes station enablement through local settings and keeps disabled cached data visible. Map markers and comparisons use enabled stations only.
- Provider identity, station identity, coordinates, timestamps, units and quality text remain available for diagnostics and later scoring evidence.

## Basemap architecture decision at 0.2.0
The existing canvas uses a simple longitude/latitude projection over bundled Natural Earth GeoJSON. OpenSeaMap web tiles use a slippy-map/Web Mercator model, while official raster folios such as KAP carry their own georeferencing. Directly placing either behind the current canvas would not prove alignment. No package is bundled until an exact official download is available and its calibration, projection, attribution and coverage are validated against known station/GRIB coordinates. Public tile scraping is prohibited. The current basemap remains the offline fallback.


## 0.4.0 Stage 4A architecture
- `providers.py` adds a third adapter, NOAA Aviation Weather Center METAR. EGHI and EGHH are requested independently with documented JSON, converted directly from METAR knots/hPa/°C into the canonical observation object, then stored through the unchanged SQLite/cache path.
- `kap.py` is a standard-library BSB/KAP reader. It validates dimensions, projection, calibration references, palette depth and row widths before creating an indexed PNG. The source path must remain under the configured basemap folder. Derived PNGs are content/mtime-keyed under local application state, not the repository.
- KAP geographic bounds come from REF points. The browser uses Mercator-aware source-row sampling in horizontal strips while the Nightjar canvas remains longitude/latitude. Plain PNG/JPEG/WebP imagery continues to use owner-supplied bounds.
- `grib2.py` retains bounded GRIB2 support but now labels the supplied ARPEGE/ECMWF/ICON-EU/MFWAM products and the supplied wave, precipitation and cloud parameters. A buffered simple-packing path reduces import time without adding native dependencies.

## 0.4.0 watched-GRIB startup recovery
`Application` treats the persisted `grib_folder` setting as recoverable user input rather than a startup prerequisite. The startup scan is attempted after the independent import cache is restored. A missing, disconnected, permission-denied or otherwise unavailable saved folder is recorded as a bounded startup diagnostic and exposed as `grib_folder_needs_selection`; it does not escape the constructor or stop the loopback server. The persisted setting remains visible so the user can identify the stale location. A successful explicit scan validates directory enumeration before replacing the setting, then marks the folder available for the current process. SQLite observations and settings, imported forecast copies, reports and basemap derivatives are not cleared or migrated by this recovery path.

## v0.4.1 reliability and selection additions

### GRIB inventory
`Application.file_meta` is persisted in SQLite settings as `grib_inventory`. Each record stores source path/name, SHA-256 fingerprint, import batch, imported-at UTC time, local-state backup path and replacement status. Folder rescan hashes before decode: unchanged content reuses the current decoded object; changed content is decoded afresh. A successful external scan is copied only to `%LOCALAPPDATA%\NightjarWeather\grib-backups` for failure recovery. If the next same-name replacement fails, the verified backup is decoded and labelled as the previous usable copy. Source files are never deleted. Exclusion settings use source path and batch ID and are applied by `_included_files()` before map/comparison work.

### Multi-chart KAP basemap
The KAP folder index reads only external headers to collect calibration, bounds, projection and scale. Select-all mode intersects this index with persisted analysis bounds. The browser requests local-state PNG derivatives only for intersecting charts, chooses the nearest scale denominator for the current viewport and crops every draw to chart/view intersection. Unsupported/un-calibrated files have explicit skip reasons. Natural Earth remains the offline fallback.

### Provider and station model
The catalogue now includes region, station type and optional licence text. Collection enablement remains a server setting. Group/search/filter state is browser local storage and never changes collection. Met Éireann current-day JSON is converted from `Europe/Dublin` civil time to UTC and stored with `provider-not-quality-controlled`; CC BY attribution is retained in the catalogue and release records.

### Direction evidence
Every speed-eligible matched row remains in the comparison. If observed speed is calm (<=0.5 kn), or direction is variable/missing, only direction metrics are excluded. Otherwise signed direction error wraps to `[-180°,180°]`; MAAE is the arithmetic mean of absolute wrapped errors. Forecast and observation directions are meteorological true-north wind-from. No score/rank is generated.


## v0.4.2 startup, cache and forecast-analysis flow

The server is constructed without decoding retained files or walking chart libraries. After the loopback listener is ready, a background restore task loads retained imports and refreshes the external-chart index. Task records are lock-protected and report label, filename, completed and total. The remembered external GRIB directory is never scanned at startup or by a monitor; only the user-triggered scan endpoint calls `scan_folder`. SHA-256 identifies replacements; decoded `GribFile` objects are cached under local state by schema and fingerprint. KAP metadata is persisted in local state and browser requests select at most 24 coverage-aware visible tiles, allowing adjacent scales where that closes viewport gaps.

GRIB layer discovery is server-owned. The browser requests multiple named overlays at one exact valid time. Mean wind/current vectors pair U/V fields on a common time/grid/level; scalar fields use canonical display units. Missing layers return an explicit unavailable result without time fallback. The fixed-point meteogram reads supported values directly at each decoded valid time. The comparison path removes zero-sample series only from presentation/evidence, not from inventory.

Hashing uses a bounded four-worker thread pool because it is I/O-bound. Decode remains serial; `scripts/benchmark_decode.py` compares one and two workers on the target folder without changing runtime settings.

## v0.5.0 replay and shared-state architecture
`replay.py` is a read-only ingestion boundary. It streams the sparse Expedition copy into a local SQLite derivative keyed by source SHA-256. The original is checked before and after indexing; only bounded/down-sampled rows are returned to the browser. Source path and UTC start are settings, so a restart reopens the derivative rather than retaining the CSV in memory. No file watcher, network connector or live Expedition handle exists.

Ground-wind vector methods live in `expedition_log.py` and return method/assumption/missing-input metadata with the value. The UI may not suppress these qualifiers.

`Store` serializes every operation on the single `check_same_thread=False` SQLite connection. Application-level re-entrant locks serialize whole GRIB scans and whole basemap indexes; this avoids two background/manual operations mutating inventories while the threaded HTTP server continues to serve snapshots.

Decoded GRIB values are packed float32 arrays. A schema-3 disk pickle and a process fingerprint map reuse unchanged objects. Upload validation decodes the temporary payload once before bounded atomic replacement.

The basemap index stores one signature and result per relative chart path. A repeated index reuses unchanged entries and re-reads only changed/new charts. Status reports full index/intersection/skip/gap metadata; the viewport endpoint reports the actual selected subset and bounds. The browser's empty report `tiles` list is not a render trace.

## v0.5.1 presentation and selection architecture
The replay browser state is a UTC clock plus an index into the bounded timeline payload. Rendering slices through that index, samples eligible ground-wind rows at least 60 seconds apart, and draws wind-from shafts from each position toward the logged/derived bearing. Speed changes the UTC clock multiplier; jump uses binary search in the current payload or requests a new bounded timeline starting at the target.

The analysis card uses normal document flow: speed/live table, direction region, histogram region and evidence region. None is absolutely positioned. A final high-specificity collapsed-layout rule removes only the inventory and left splitter and assigns the map column to the sole workspace track.

Basemap selection scores indexed charts by newly covered viewport sample points, then scale fit and centre distance. It fills the 24-tile budget with remaining near-scale charts and orders broad scale denominators before detailed charts for canvas compositing.
