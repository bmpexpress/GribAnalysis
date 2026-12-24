# Current implementation context — v0.7.9
This section takes precedence over the historical sections below.
- Runtime: Python 3.11+ (3.12 to 3.14 recommended on Windows ARM64), with NumPy and h5py. Both imports are optional in code: without NumPy the pure-Python decoder is used; without either, UKV download reports why it is unavailable. Keep both decoder paths giving the same values.
- `grib2.py`: `inspect_file` reads metadata only. `Field.values` is a `LazyValues`; use `Field.data()` or `value_at()`, never assume a list. Decoded fields share a 256 MB cache. A source whose size or time changed raises `SourceUnavailable` and must be scanned again.
- `grib_cache.py`: decoded cache `v4-<sha256>.njwx`, compressed per field with an index. Chosen over NetCDF because single fields read back in milliseconds and it needs no native library. Change the version if the layout changes.
- `ukv.py`: anonymous HTTPS from the Met Office AWS bucket, only when the user asks. Regridded from Lambert azimuthal equal-area to 0.025 x 0.02 degrees. Only the area of the map view is fetched, through `RemoteFile`; HDF5 files are opened one at a time under a lock and always closed. Keep the attribution. Requests use a generic client name and no personal details.
- `server.py`: one background decode worker. No raw copies of imported files. Startup never lists the external GRIB folder; it restores caches for files already known. `/api/forecast-map` accepts `bounds=w,s,e,n` and returns a grid; without it the older points format is returned. `POST /api/ukv` starts a download.
- `web/field_render.js`: pure functions for sampling, heatmap, contours, arrow lattice and axis labels; tested with Node. Draw from grid positions, never from screen positions.
- Wind arrows point downwind. Vectors interpolate U and V, never degrees.
- `live_expedition.py`: waypoint values use the `wp_` prefix and must never become boat position. `ground_wind` in the status gives the current method and whether it is scored. Each connection has its own stop event, so an old worker cannot restart.
- Expedition network format: `#boat,channel,value,...*XX`. The checksum is the XOR of every character before `*`, including `#`. Channel numbers match `REPLAY_FIELDS`. The direction reference is not stated in the messages, so the user chooses it.
- **Boat wind is water wind.** TWS/TWD (channels 5 and 6) from the boat are relative to the water, not the ground. Forecasts are ground wind. Ground wind is GWD (channel 94) and GWS (channel 95), identified from a capture on 23 December 2026: water wind plus set and drift matched them within 0.02 kn and 0.1°. Never compare or score water wind against a forecast as if it were ground wind. `ground_wind()` applies the order: GWD/GWS, water wind plus current, apparent wind. Boat rows stored by v0.7.7 and earlier are recognised by quality label (`WATER_WIND_QUALITIES`) and left out of comparisons; never reuse those labels.
- Expedition also sends lines beginning `E,` and `X,`. They are not boat data and are ignored.
- Expedition input stays receive-only. Never write to Expedition files, database, configuration or connections. The GRIB folder is read-only. Do not try to open `.gre` files.
- `chart_tiles.py`: `ChartPreparer` runs `kap.build_tiles` in helper processes (spawn), with charts on screen first. `get` returns None while a chart is being prepared; never wait for it in a request. Helpers end if the app disappears.
- `kap.py`: `build_tiles` cuts a chart into 512-pixel PNG tiles at full size and each halving, in one `.tiles` file in the app's cache. `web/basemap_tiles.js` chooses the tiles and their loading order; `app.js` loads, retries and releases them.
- `web/point_chart.js` draws Fixed Point Forecast. Forecast data keep current direction as "from"; the page shows "towards" through `NightjarPointChart.direction`.
- `overall_agreement`: equal weight for each station that every scored forecast has in common; the boat is excluded and returned separately as `boat`, with one reading a minute.
- `boat_track` holds the received track. `track_segments` breaks the line at gaps and impossible jumps.
- Page close: `/api/page-closed` starts a timer; any later GET keeps the app running.
- `remove_grib` deletes only the app's decoded cache, never the source file.
- Rollback copies of the 0.7.8 files are in `.old/pre_0.7.9`.
- Unresolved items are in `Known_Issues.md`.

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

# Current implementation context — v0.7.3
- Read-only TCP/UDP format selector: existing Expedition/NMEA 0183 text, NMEA 2000 compact candump text (29-bit ID and hex), or Digital Yacht iKonvert/NavLink2 RAW !PDGY (Base64). No gateway commands, hardware CAN access, or source writes.
- Decodes PGN 130306 wind, 129025 position, 129026 COG/SOG, 128267 depth below transducer and 127250 heading. Only a complete true-north wind frame with recent position is stored for comparison; apparent wind is kept separate. Depth uses metres; magnetic references are not relabelled as true.
- Expedition native raw PGN framing and direct iKreate replay log compatibility are not verified; existing Expedition text/log support is unchanged. Multi-frame PGNs and other envelopes are out of scope. Use one trusted local gateway feed. Verify hardware integration before onboard use.
- References: https://github.com/digitalyacht/NMEA2000-Simulator-App and https://github.com/digitalyacht/iKonvert; captured RAW envelope: https://github.com/canboat/canboat/discussions/286.

# Previous implementation context — v0.7.2
- Use the map-first v0.7.1 behavior below as the base; the runtime and package version are now 0.7.2.
- Polling must not replace active or unsaved GRIB, basemap, replay, refresh and scoring input. Only clear saved drafts after the matching operation succeeds.
- Basemap tile requests and clipping use projected canvas bounds, not only the logical map extent. Do not stretch the map or fabricate coverage beyond available charts.
- Keep display interpolation semantics and cache schema unchanged. Reuse surface samples for the same layer and extent; simple byte-aligned GRIB2 retains the same value formula.
- Do not infer Windycator access/units or Digital Yacht/Expedition wire schemas without a verified source. Keep Expedition receive-only.

# Previous implementation context — v0.7.1
- Runtime/package version: 0.7.1.
- UI contract: map + valid-time control + compact toolbar at startup. Forecasts, Forecast Layers, Basemap, Live Weather, Comparison/Scoring, Fixed Point Forecast, Log Replay and Expedition Sources are separate floating windows/panels.
- Multi-forecast contract: selected files are independent map overlays. Each model/variable can enable multiple visualisations concurrently. Group visibility is separate from include/exclude state.
- Interpolation contract: scalar surfaces are interpolated only for display. Vector surfaces interpolate U/V and derive magnitude; never interpolate direction degrees directly.
- Wind barbs use conventional 5/10/50 kn half/full/pennant increments.
- Expedition freshness is based on `last_message_at`, not socket state. Missing Expedition source fields are not inferred. TCP/UDP port and onboard acceptance remain user-supplied gates.
- The v0.6.2 cold-load `resizeFrame` regression remains covered: one declaration exists before any startup layout call.

# v0.7.1 implementation note
- Native folder dialogs select paths on the host running the HTTP server. UDP receives datagrams without sending or handshaking; it requires an inbound flow to the chosen local port. GUI controls retain unsaved Expedition entries during polling. Latest-only scan is an opt-in import filter, distinct from comparison-time run filtering. Forecast Layers can be hidden and reopened from the menu.

# Historical implementation context — v0.6.2

- Runtime/package version: 0.6.2. Baseline v0.6.1 had 63 passing tests; v0.6.2 has 68 passing tests.
- UI contract: startup is map-only. Forecasts/basemap, stations/refresh, live observations, analysis/scoring, Expedition inputs and the fixed-point meteogram are separate draggable, resizable windows inside the workspace. Do not restore the persistent left pane or permanently split the map.
- The GRIB layer menu is edge-docked and minimisable. The live table is a separate window. Wind speed, true wind direction and the meteogram must remain isolated; the speed-error histogram was deliberately removed.
- The scoring matrix is a first-class toolbar action and uses the existing common-overlap ranking rules and user-selected MAE/MAAE limits.
- Live Expedition is implemented in `live_expedition.py`. It is strictly read-only: TCP client receive-only or read-only sparse log tail. Never add writes, outbound commands, NavLink changes or automatic port probing.
- Dynamic boat observations use provider `Expedition` and station ID `EXPEDITION_BOAT`. They flow through the normal observation store and comparison endpoint.
- Ranking formula: per-component `max(0, 100 × (1 − error/limit))`; agreement is the mean of available speed/direction components. User controls MAE and MAAE limits. Rank only exact observation timestamps shared by every eligible model.
- The map uses an aspect-preserving local equirectangular canvas transform. Do not restore independent x/y stretching.
- Standard centre-74 UKV GRIB2 with a UKV filename is labelled `UKV`. `grbenc01` is an encrypted Expedition container, not standard GRIB2; retain the explicit blocker until a documented decoder or standard export exists.
- Current onboard gates: live TCP/log trial, non-interference, reconnect, actual UKV GRIB2 matching, and Surface/KAP visual QA.

# AI Context

## Product intent

Nightjar Weather helps a navigator compare loaded GRIB forecasts with observations while preserving human judgement. Expedition remains the navigation/routing application and must not be modified or disrupted.

## Current baseline

- Version: 0.6.2; map-first popup workspace layered over the v0.6.1 read-only live Expedition and approved discrete-location scoring implementation.
- Target: Windows 11 ARM64 Surface Pro, 16 GB RAM, mouse-first 1080p UI.
- Runtime: Python 3.11+ standard library, local HTTP server, vanilla HTML/CSS/JS, SQLite.
- Time storage: UTC ISO 8601. Display: browser's UK local time by default.
- Default wind unit: knots; direction: degrees true; pressure: hPa; temperature: Celsius.
- Repository already has its own `.git`; never replace or recreate it.

## Approved scope now

GRIB2 import and replacement tracking, standard UKV GRIB2 labelling, offline Natural Earth/KAP map, cached permitted station and read-only live Expedition observations, persistent non-destructive GRIB inclusion controls, forecast-versus-measured speed/direction evidence, and approved common-overlap model agreement ranking. The map-first UI and independent popup windows are the current presentation contract. Encrypted `grbenc01`, GRIB1, blending/export and routing advice remain out of scope.

## Approval gates

Copied-log replay, receive-only live Expedition TCP/log-tail input, explicitly qualified ground-relative wind and the documented common-overlap agreement ranking are approved. Do not add outbound Expedition/NavLink/instrument commands, automatic port probing, blending/export, C-MAP access, AIS weather, GPX route logic or AI advice without new explicit approval. Never write to Expedition files, database, configuration or network connections.

## Design rules

- Prefer zero/native-free dependencies for ARM64 reliability.
- Keep providers, storage, GRIB parsing and UI separable.
- Unsupported data must be visible with a reason, not silently skipped.
- Never present cached data as current; preserve provider timestamps.
- Keep diagnostics local and omit exact imported-file paths from exported reports.
- Add tests and update `CHANGELOG.md`, this file, and requirement status for each behaviour change.


## Historical reliability and Stage 4B rules added in 0.4.2

- `Application.__init__` must not decode GRIBs or index chart libraries. The loopback server/browser starts first; background tasks expose operation, filename, completed and total.
- Full content fingerprints detect same-name replacements. Decoded objects are cached by fingerprint; external KAP metadata is cached outside Git. Up to four workers are allowed for I/O hashing only. CPU decode stays at one worker until `scripts/benchmark_decode.py` shows a repeatable target-laptop benefit.
- The selected valid time is authoritative across overlays. Missing gust or another field returns an unavailable layer at that exact time; it must not select a neighbouring time.
- Stage 4B layers are mean wind, gust, pressure, temperature, supported waves and supported currents. Map pointer values and fixed-point meteograms are analysis aids, never navigation output.
- A 0% run is retained in inventory and history but excluded from comparison plots, legends and evidence tables. Report outside-grid separately from no usable matches. The old scoring gate was superseded by the approved v0.6.1 common-overlap method.
- External KAP source assets remain outside Git. Load only the visible zoom-appropriate tile set and preserve Natural Earth offline fallback.
- At v0.4.2, Stage 5 boat replay, live Expedition, scoring/ranking and UKV were not yet approved. Those first four items were later implemented under explicit approvals; blending/export, encrypted UKV and GRIB1 remain unavailable.

## Observation refresh behaviour added in 0.1.1

- Build one percent-encoded Marine Institute IWBNetwork URL per station; quotes and `>`/`<` operators must not be sent literally.
- Refresh M2, M3 and M5 independently. Upsert successful rows only and never clear cached observations because a request fails.
- Record the station ID, exact query URL, HTTP status and at most 512 characters of normalised upstream error text in local diagnostics.
- Report `success`, `partial` and `total_failure` distinctly. A partial refresh remains usable; a total failure returns an upstream-service error while retaining cache.

## Interactive map behaviour added in 0.1.2

- Loaded forecasts are individually selectable from the inventory or their map coverage. Selection highlights one coverage without removing the others.
- The offline canvas supports pointer-drag pan, wheel/button zoom, reset and **Fit selected**. These controls do not request map tiles or any other network resource.
- The time slider uses decoded valid times from the selected GRIB. Its local API response contains a bounded spatial sample of the actual decoded field values at that valid time, not only metadata or a moving coverage rectangle.
- A matching U/V pair is rendered as wind vectors in knots. If the forecast has no U/V pair at that time, the UI renders a decoded scalar field and labels its parameter, native units and displayed range.
- Buoy refresh, SQLite cache retention, station age labels and the observation comparison chart remain the 0.1.1 implementation and must continue to work while offline.


### Observation coverage and station management added in 0.2.0
- Observation providers are represented separately and every station request fails independently. Never remove cached rows because a provider or station fails.
- Enabled sources are Marine Institute M2/M3/M5 and NOAA NDBC mirrors of UK Met Office 62103 Channel Lightship and 62107 Sevenstones Lightship.
- NDBC standard meteorological wind values are converted from m/s to knots. Pressure remains hPa, temperatures Celsius, wave height metres and wave period seconds. Preserve original timestamps and provider identity.
- Station settings are stored as a disabled-key list. Disabling a station excludes it from refresh/comparison but never deletes history.
- Freshness thresholds are source-specific: 180 minutes for the Marine Institute buoys and 120 minutes for NDBC stations. These are eligibility flags, not sensor-quality guarantees.
- The UI/API must state current, stale, missing, suspect, failed or disabled and give an exclusion reason.

### Basemap decision updated during 0.2.0
- The owner authorised investigation and, where suitable, integration of official OpenSeaMap offline chart downloads for weather analysis only, with Solent first, then Channel/approaches and Irish Sea.
- Official packages are preferred over GSHHG, EMODnet or locally rendered OSM extracts. Never prefetch or bulk-download public OSM/OpenSeaMap tiles.
- No current package with verified coverage, downloadable content, package-specific reuse terms and a rendering/alignment path was available in this build environment. The existing bundled Natural Earth GeoJSON therefore remains the active fallback.
- A future 0.2.x basemap change must validate the exact package, its notices/attribution, KAP/PNG calibration or projection, and overlay alignment before release. OpenSeaMap is not to be represented as a navigation chart inside Nightjar.

### Layer issue carried to Stage 4
- Mean/sustained wind and gust are different fields at the same valid time, not different timesteps. Stage 4 (v0.4.0) must add explicit selectable overlays (mean wind vector/speed and gust shading/contours) and tests that bind both to the selected valid time.


### Stage 3 evidence layer added in 0.3.0
- Comparison windows are 3, 6, 12, 24 and 48 hours and must filter SQLite with numeric UTC epoch comparison. Return explicit UTC `window_start` and `window_end`; the browser chart uses those bounds rather than the min/max of whatever points happen to exist.
- Plot observation points at their actual provider timestamps. X-axis ticks are adaptive to rendered width and time span, show date/time in UTC, and redraw with the observations after a window or panel resize.
- Evidence rows identify model, run time, source file, observation timestamp, forecast valid time, station/provider, time delta, forecast/observed wind speed, signed error and absolute error. Reject out-of-grid, out-of-valid-time and over-90-minute matches with a visible reason.
- Summary evidence is bias, MAE, RMSE, sample count and temporal coverage. Do not add a 0-100 value, winner, ordering or ranking until G2 is explicitly approved. The worked proposal is `docs/STAGE3_SCORING_PROPOSAL.md`.
- Layout split sizes are browser-local UI state. The external basemap is a path reference plus explicit geographic bounds; images remain outside Git and outside app state. Natural Earth is always the offline fallback and every external image remains marked as weather-analysis-only/non-navigation.
- Owner live evidence: Channel Lightship 62103 and configured Sevenstones Lightship 62107 have readings. The owner's phrase “seven sisters” refers to configured Sevenstones and must not create or rename a station.
- Stage 2 is complete. Bryn confirmed every Stage 2 acceptance check passed except Expedition non-interference. The Expedition check is explicitly deferred to a later version because Bryn cannot currently access Expedition; never describe it as passed, and do not use the deferral to block Stage 3.


### Stage 4A added in 0.4.0
- First new feed: NOAA Aviation Weather Center METAR, using documented credential-free machine access for EGHI Southampton Airport and EGHH Bournemouth Airport. Treat these exposed airport observations as Solent-area context, not open-water substitutes. Requests are per station, at most 48 hours, and use existing cache/failure semantics. 
- KAP sources remain under the user-selected external basemap folder. `kap.py` parses BSB RA/KNP/REF/RGB/IFM metadata and RLE rows; `server.py` stores only a derived PNG under local state. The browser draws calibrated Mercator images in strips. Natural Earth and non-navigation wording are mandatory fallbacks/safety controls.
- Verified external GRIB2: ARPEGE, ECMWF, ICON-EU and MFWAM-AROME. Preserve filename-based model refinement for centres shared by multiple products and the expanded wave/precipitation/cloud labels.
- Stage 4B is still separate: do not claim independent mean-wind/gust controls, full layer selection, scoring, Expedition or blend/export work in 0.4.0.

### v0.4.1 implementation rules
- Bryn's corrected trial result is authoritative for regression scope: all seven v0.4.0 stations (M2, M3, M5, 62103, 62107, EGHI and EGHH) loaded correctly. Never describe “two airports only” as a reproduced defect.
- Added permitted feeds are EICK, EGJB, EGJJ and EGHE via Aviation Weather Center METAR, and `valentia`/`roches-point` via Met Éireann's CC BY 4.0 current-observation JSON. Met Éireann rows are explicitly not quality controlled, use Irish local civil time at source, and are converted to UTC before caching.
- Bramblemet, Chimet, Sotonmet, Cambermet, Emsmet and WeatherFile station CSV access remain useable sources. AuraWind, Windycator and Netweather Stations can also be used as sources. 
- Station display state (`group`, search and freshness/type/variable filters) is browser-local and must not change the server-side enabled/disabled collection set. Configured stations remain visible even with no cache.
- Station status vocabulary is `live`, `stale`, `no_recent_data`, `disabled`, `feed_error`; a feed error retains and shows cached data. Quality is a separate label.
- GRIB identity is source path plus SHA-256 content fingerprint. An unchanged fingerprint is not decoded again; a changed fingerprint is. Failed same-name replacement retains the preceding verified local-state backup and is labelled. Do not silently reuse it as if it were the replacement.
- A download timestamp is shown only when authoritative metadata exists. Current folder/upload ingestion is labelled **Imported at**. UTC model run and forecast valid times are separate fields.
- File and batch exclusion is persistent, non-destructive and removes the item from map and comparison paths while keeping it in the inventory.
- Comparison direction is meteorological true-north wind-from. Signed circular error is `((forecast - observed + 180) % 360) - 180`; MAAE uses its absolute value. Calm (<=0.5 kn), variable and missing direction are excluded with counts, while valid speed pairs remain.
- Basemap Select all indexes calibrated KAP headers in place, filters by saved analysis bounds and uses the nearest available scale at the current zoom. Skipped tiles are diagnostic; source charts stay outside Git; Natural Earth, attribution and non-navigation wording are mandatory.

## Stage 5 rules added in 0.5.0
- Open only a user-selected Expedition copy for reading. Index derivatives under local state and verify source size, mtime and SHA-256 are unchanged. Never watch or open a live Expedition file.
- Restore copied-log source and UTC start time. Keep the full source out of browser/Python resident collections; query a bounded persistent SQLite derivative.
- Derive ground-relative wind only from a complete apparent-wind/GPS vector or complete true-wind/current vector. Return method, assumptions and missing inputs with every result.
- Serialize all operations on the shared SQLite connection. Serialize complete GRIB scans and complete KAP indexes independently; status requests remain available.
- Persist per-chart signatures and reuse unchanged KAP metadata. A status report without viewport tiles cannot prove a render failure or continuous coverage. Use actual `/api/basemap-tiles` bounds, truncation and sampled gaps at the affected viewport.
- Keep score/ranking disabled: user feedback or a question is not G2 approval.

## v0.5.1 rules
- Never enumerate or scan the configured external GRIB directory at startup or on a timer. Only the explicit `/api/scan` user action may call `scan_folder`. Retained uploads and other cached app state may still restore after the dashboard opens.
- Keep `GRIB_CACHE_SCHEMA = 3` unless the serialized `GribFile` representation actually changes. A release number alone must not invalidate decoded caches.
- Replay map state is progressive: draw `points[0..replayIndex]` only. Track, current point and one-minute ground-wind barbs are black. A barb shaft extends from the boat position toward `ground_direction_deg` (meteorological wind-from), not toward `direction + 180°`.
- Keep replay source read-only and bounded in the browser. Playback speed advances against logged UTC time; UTC jump and map tooltip fields operate on the indexed derivative.
- Direction chart, histogram, live table and evidence/delta notes must remain separate document-flow regions. Hiding the menu must remove only the left pane/splitter and leave the map/comparison column visible.
- Viewport tile selection may combine adjacent scales when needed for coverage. Prefer sampled viewport coverage before centre proximity, retain the 24-tile cap, draw broad charts before detailed charts and preserve Natural Earth fallback.
- Distinguish evidence from inference: code confirms why a scan is expensive, but current diagnostics do not prove that a release update caused the reported reload. East-of-Isle-of-Wight selection logic is synthetically verified; actual package coverage/rendering remains a laptop check.
