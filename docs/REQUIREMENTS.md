# v0.7.9 requirements status
The eight items agreed after the v0.7.8 laptop test are implemented. Checks on the Surface are listed in `TEST_PLAN.md`; open points are in `Known_Issues.md`.

# v0.7.8 requirements status
Everything requested in the v0.7.7 review is implemented. Checks on the Surface are listed in `TEST_PLAN.md`; open points are in `Known_Issues.md`.

# v0.7.7 requirements status
- Implemented: corrected GRIB decoding, background decode and cache, no raw copies, automatic removal of stale caches, UKV download, stable heatmap, zoom-dependent arrows and barbs, Now button, ribbon icons and loading symbol, chart loading state, axis rounding, Live Boat Data name, arrow direction, separate waypoint fields, Expedition network format, ten more stations.
- Implemented for display only: ground wind derived from water-relative or apparent wind.
- Not implemented, with reasons in `Known_Issues.md`: PGN 126720, Windycator and the station lists of other products.
- Position for true-north wind observations must be at most 60 seconds old.

# v0.7.5 requirements status
- Four-field Expedition !PDGY envelope supported; original seven-field envelope retained.
- PGN 129025 and complete PGN 129029 position accepted; fragmented 129029 frames and AIS own-vessel identity not yet supported.
- Position must be recent (10 seconds) for true-north wind observations; other behaviour unchanged.
- Target-device tests pending; no additional dependencies.

# v0.7.3 requirements status
- Read-only TCP/UDP format selector: existing Expedition/NMEA 0183 text, NMEA 2000 compact candump text (29-bit ID and hex), or Digital Yacht iKonvert/NavLink2 RAW !PDGY (Base64). No gateway commands, hardware CAN access, or source writes.
- Decodes PGN 130306 wind, 129025 position, 129026 COG/SOG, 128267 depth below transducer and 127250 heading. Only a complete true-north wind frame with recent position is stored for comparison; apparent wind is kept separate. Depth uses metres; magnetic references are not relabelled as true.
- Expedition native raw PGN framing and direct iKreate replay log compatibility are not verified; existing Expedition text/log support is unchanged. Multi-frame PGNs and other envelopes are out of scope. Use one trusted local gateway feed. Verify hardware integration before onboard use.
- References: https://github.com/digitalyacht/NMEA2000-Simulator-App and https://github.com/digitalyacht/iKonvert; captured RAW envelope: https://github.com/canboat/canboat/discussions/286.

# v0.7.2 requirements status
- Settings edits survive polling until applied. Tests on the target browser are pending.
- Calibrated basemaps can draw across the full visible canvas where local chart coverage exists; projection remains aspect-preserving. Real KAP coverage/visual checks are pending.
- Optimize byte-aligned GRIB2 simple packing and repeated map rendering without changing formats or forecast values. Representative timing measurements are pending.
- Windycator access and new Digital Yacht/Expedition input formats are not implemented; source contracts and representative fixtures are needed.

# v0.7.0 implemented requirements
- REL-070-01: runtime/package version and current records identify 0.7.0.
- UI-070-01: startup contains map, time control and compact toolbar; tools are separate windows/panels.
- MAP-070-01: multiple forecasts can be displayed concurrently with stable model colours.
- MAP-070-02: variable visualisations are independent multi-select controls.
- MAP-070-03: scalar display interpolation and U/V vector interpolation cover the visible field; legends show ranges/units.
- MAP-070-04: wind barbs encode 5/10/50 kn with visibly shorter half barbs.
- PLOT-070-01: Fixed Point Forecast has separate wind-speed and 0–360° wind-direction regions.
- PLOT-070-02: comparison Y-axis is drag-adjustable and has Auto reset.
- LIVE-070-01: Live Weather has direct refresh.
- EXP-070-01: top status shows last received data time/age with ≤5 s green, 5–30 s amber and >30 s/disconnected stale.
- EXP-070-02: TWD, TWD Gust, TWS, TWS Gust, current rate and current set are shown only when supplied; missing is `—`.

# Historical v0.6.2 implemented requirements

- UI-062-01: Start with the aspect-preserving map as the only full workspace surface.
- UI-062-02: Open forecasts/basemap, stations/refresh, live observations, analysis/scoring, Expedition inputs and meteogram as independently hideable, draggable and resizable in-workspace windows.
- UI-062-03: Dock the GRIB overlay menu at the map edge and allow it to be minimised.
- UI-062-04: Expose the scoring matrix directly from the top toolbar.
- PLOT-062-01: Keep wind speed, circular true wind direction and the fixed-point meteogram in distinct regions/windows.
- PLOT-062-02: Remove the speed-error distribution plot.
- REL-062-01: Runtime/package version is 0.6.2 and release, context, documentation, test and verification records agree.

# v0.6.1 implemented requirements

- EXP-LIVE-01: Configure read-only TCP stream or sparse Expedition log tail; off by default.
- EXP-LIVE-02: Never write to the source, send commands or alter Expedition settings.
- EXP-LIVE-03: Cache normalised boat position/TWS/TWD and expose connection/error/reconnect state.
- SCORE-01: Compare at each selected fixed station or live boat location for 3/6/12/24-hour windows (48 hours retained).
- SCORE-02: Rank only model rows sharing the same observation timestamps.
- SCORE-03: User-selectable MAE-kn and MAAE-degree zero-score limits; 100 perfect, 0 at/above limit.
- SCORE-04: Toggle actual measurements/errors and rankings; retain sample counts and component scores.
- MAP-01: Preserve geographic aspect on resize and menu collapse.
- UKV-01: Label supported standard UKV GRIB2 as UKV.
- UKV-02: Detect encrypted Expedition `grbenc01` containers and show the standard-export remediation instead of misreporting corruption.
- DOC-01: Update context, changelog, release notes, known issues, architecture, decisions, requirements, test plan, user guide and verification record together.

# Requirements status — milestone one

| ID | Requirement | Status | Evidence / next step |
|---|---|---|---|
| M1-01 | Run locally on Windows 11 ARM64 | Implemented; hardware verification pending | Standard-library Python, loopback server, ARM64 scripts; run on BRULU-SURFACE |
| M1-02 | Import standard GRIB2 and explain failures | Implemented and sample-verified | 260/260 supplied standard fields decoded; UKV rejected clearly |
| M1-03 | Use latest run by default and retain imports | Implemented for file/batch selection | Inventory preserves imports, groups batches and persistently includes/excludes files or batches without deletion |
| M1-04 | Offline map with GRIB and station overlays | Implemented | Bundled Natural Earth GeoJSON; canvas does not require tiles/network |
| M1-05 | Fetch and cache public observations | Implemented | Marine Institute M2/M3/M5 ERDDAP adapter; SQLite cache |
| M1-06 | Flag stale/missing/failed observation data | Implemented for age/fetch failure | Formal scoring eligibility thresholds require approval |
| M1-07 | Forecast-versus-measured wind chart | Implemented | Nearest loaded forecast time and nearest grid point; 3/6/12/24/48-hour views |
| M1-08 | Restore session/settings | Implemented | SQLite settings, retained imports, browser theme |
| M1-09 | Day/night modes | Implemented | Persistent theme control |
| M1-10 | Stop collection when app closes | Implemented with documented browser limitation | Explicit reliable Stop app; page-close beacon is best effort |
| M1-11 | Local diagnostics | Implemented | Redacted status/error JSON in local reports directory |
| M1-12 | Do not interfere with Expedition | Implemented | Running app has no Expedition path, database or network access |
| NEXT-01 | Boat log replay/live integration | Deferred, approval required | Supplied copied log inspected only |
| NEXT-02 | 0–100 score and model ranking | Deferred, approval required | Need worked, approved method and matching/quality rules |
| NEXT-03 | Blending and Expedition GRIB export | Deferred | Requires grid/time method and practical Expedition routing test |
| NEXT-04 | UKV | Deferred by owner | Need supported standard UKV GRIB2 source |
| OUT-01 | GRIB1 | Out of scope by owner decision | None |

## 0.1.1 observation-refresh evidence

- **M1-05:** each of M2, M3 and M5 is now fetched independently; successful observations are upserted without deleting cached rows for failed stations.
- **M1-06:** the status and refresh response distinguish complete success, partial success and total upstream failure.
- **M1-11:** diagnostics now include per-station HTTP status, encoded query URL and a bounded upstream error excerpt; imported-file path redaction remains unchanged.

## 0.1.2 map-control and valid-time evidence

- **M1-03:** each loaded file now has an independent UI selection state and decoded valid-time list. Selecting a forecast does not delete, disable or conceal the other files.
- **M1-04:** the bundled offline map now supports pan, zoom, reset and **Fit selected**; selected and non-selected coverages have distinct highlighting while station markers remain visible.
- **M1-04 / M1-07:** time controls request and render a bounded sample of decoded grid values for the selected valid time. Matching U/V fields render as wind vectors; scalar-only files render a labelled native-unit field.
- **M1-05 / M1-06:** the 0.1.1 per-buoy refresh and cache-retention code paths are unchanged and continue to pass their success/partial/total-failure tests.
- **M1-12:** all new map operations are local canvas transforms or loopback API calls and add no Expedition access or online map dependency.


### 0.2.0 Stage 2 evidence
- **R-OBS-01:** Added NDBC-hosted UK Met Office Channel Lightship 62103 and Sevenstones Lightship 62107 alongside Marine Institute M2/M3/M5. Wind, gust, pressure, temperature and wave fields are normalised when present; provider and timestamps remain explicit.
- **R-OBS-02:** Implemented provider/station catalogue, enable/disable without deletion, latest observation summary, per-source freshness thresholds, six status states and explicit exclusion reasons.
- **R-VIS-01:** Enabled stations remain map-visible; disabled history remains cached. Wave summary fields are present for later chart/layer use.
- **R-REL-01:** Added provider/station isolation, malformed-row handling, migration, stale-data and disable/retention tests. Existing partial/total failure tests remain passing.
- **R-MAP-01:** Official OpenSeaMap offline downloads were assessed first and public tiles were not scraped. No exact current package passed coverage, package-specific terms and alignment checks; Natural Earth remains the offline fallback and the OpenSeaMap integration gap is explicit.
- **R-CMP-01 / R-VIS-02:** Mean wind and gust selectable overlays at the same valid time remain scheduled for Stage 4 / v0.4.0.

### Governing-brief completion classification
**Core delivery by v1.0:** local ARM64 operation and non-interference; GRIB2 monitoring/history/selection; permitted public and boat observations; provider/station management; variable and overall comparison; approved scoring/ranking/uncertainty; map, charts, meteograms, presets and units; copied-log and approved read-only onboard recovery; persistence/connectivity/reliability; diagnostics; packaging; approved blending and Expedition-validated GRIB2 export.

**Optional or post-v1.0:** optional AI adviser and GPX route context; UKV only after a standard permitted sample/source. AI is never required for core operation.

**Deferred by owner decision:** GRIB1 is out of scope. UKV is deferred. Full routing stays in Expedition.

**Conditional/approval-gated:** live boat access and land-wind conversion; final scoring formula; C-MAP or other licensed chart reuse; AIS-related weather only if a specific accessible weather source and rights exist; blending/export contract and practical Expedition validation; AI provider/cost/data sharing.

**Known gaps, not silently dropped:** target-Surface performance evidence; exact final sailing-area bounds; dedicated Solent observation coverage; a verified/reusable official OpenSeaMap offline package; the Stage 4 mean-wind/gust overlay selector; worked scoring approval; safe boat-data method; restart/history onboard trial; export validation; and package/recovery acceptance. The roadmap assigns these to Stages 1 and 3–10. Subject to the stated owner decisions and gates, every governing-brief requirement family is represented by R-PLAT-01 through R-SCOPE-01 and has a delivery stage. A conditional item may legitimately end as “not implemented” if its required lawful source, technical interface or approval does not exist; that outcome must be documented at v1.0 acceptance.


## 0.4.0 Stage 4A traceability
- **R-OBS-01 / R-OBS-02:** add EGHI Southampton Airport and EGHH Bournemouth Airport via the documented NOAA Aviation Weather Center METAR API; retain independent station refresh, canonical units, UTC, freshness, disablement, partial failure and offline cache.
- **R-MAP-01 / R-OFF-01:** accept calibrated external BSB/KAP charts from the selected `ref files\basemap` path, retain the external source, render through a local-state derivative, show attribution/non-navigation wording and keep Natural Earth available offline.
- **R-GRIB-01:** accept and decode the located `.grb2` ARPEGE, ECMWF, ICON-EU and MFWAM-AROME inputs, including usable map layers and model/parameter identification.
- **Not Stage 4A:** R-CMP-01/R-VIS-02 independent mean-wind and gust overlays remain Stage 4B; scoring, live Expedition, blend/export and GRIB1 remain unchanged in scope/gating.

## 0.4.1 traceability
- **R-GRIB-01 / R-REL-01:** hash every candidate, re-decode changed same-name content, report per-file scan status, retain a labelled verified backup after a failed replacement, and verify all six current revised files.
- **M1-03 / R-GRIB-SEL:** persist import batches and non-destructive include/exclude state; remove excluded items from maps and comparisons while keeping inventory/source files. Show `Imported at` separately from UTC model run and valid time.
- **R-MAP-01 / R-OFF-01:** index external KAP coverage, offer Select all, filter to analysis bounds, choose zoom-appropriate scale, crop at draw time, show skipped reasons and retain external originals, attribution, Natural Earth fallback and non-navigation wording.
- **R-OBS-01 / R-OBS-02:** preserve the corrected seven-station baseline; add EICK, EGJB, EGJJ, EGHE, Valentia and Roches Point only through supported original/licensed feeds. Keep cache on every station/provider failure and expose live/stale/no-recent-data/disabled/feed-error distinctly.
- **R-OBS-UI:** persist region/provider/type grouping, search and freshness/type/variable filters without altering collection enablement; make station status collapsible with a compact freshness count.
- **R-CMP-01:** use concise model+UTC-run labels, collision-only qualifiers, and separate details. Add true-north wind-from, wrapped signed angular error and MAAE; exclude calm/variable/missing direction with reasons without dropping speed pairs. Score/rank remains gated.
- **R-DATA-RIGHTS:** Bramblemet, Chimet, related Solentmet sites and WeatherFile station access remain awaiting permission. AuraWind, Windycator and Netweather are not scraped; paid access is not used. Met Office marine remains unadded without an exact supported endpoint and caching terms.


## 0.4.2 reliability and Stage 4B evidence
- **R-START-01:** Loopback dashboard starts before retained GRIB restore, monitored scan and KAP indexing; background task status exposes filename/progress.
- **R-CACHE-01:** Full fingerprints detect same-name changes; unchanged decoded GRIB and chart metadata results are reused from local state.
- **R-PERF-01:** I/O hashing is bounded to four workers. CPU decode remains serial pending target-laptop benchmark evidence.
- **R-LAYER-01:** Mean wind, gust, pressure, temperature, supported waves/currents are independently selectable at one exact valid time; missing gust does not change time.
- **R-LAYER-02:** Arrow/barb, contour, pointer-value and fixed-point meteogram analysis views are implemented.
- **R-HISTORY-01:** Monitored import, model/run history, latest-run selection and persistent file/batch toggles are implemented.
- **R-UX-01:** Nine presets, day/night, units/time-zone selection, complete left-pane collapse, separate station selection and A–Z live table are implemented.
- **R-CMP-02:** 0% usable runs are presentation-excluded with outside-grid/no-usable-match reasons while inventory/history remain.
- **OUT-02:** Stage 5 boat replay, Expedition, scoring/ranking, blending/export, UKV and GRIB1 are unchanged and out of this release.

## v0.5.0 requirement status
| ID | Requirement | Status | Evidence |
|---|---|---|---|
| S5-01 | Use copied Expedition log read-only | Implemented | SHA-256/size/mtime before-after proof; no live connector |
| S5-02 | Reconstruct track and wind history | Implemented | Persistent sparse SQLite derivative and map replay |
| S5-03 | UTC start selection and restart restoration | Implemented | Application settings/restart test |
| S5-04 | Ground-relative wind only with supporting inputs | Implemented | Two vector methods; assumptions/missing inputs returned |
| S5-05 | Sparse rows, units, gaps and vector cases | Implemented; convention confirmation remains owner check | Full copied-log run plus known-vector tests |
| PERF-05 | Reduce and measure GRIB memory/load time | Implemented instrumentation and lower-overhead storage; full workload check pending | float32 arrays, fingerprint reuse, status metrics |
| MAP-05 | Reuse unchanged chart index and diagnose affected viewport | Implemented; real east-IoW viewport pending | per-chart signatures and selected-bound/gap response |
| UI-05 | Compact grouped/coloured GRIBs and one menu pane | Implemented; visual laptop check pending | HTML/JS regression plus source review |
| OBS-05 | Fresh station wind, histogram and circular TWD | Implemented; live visual check pending | status-gated map glyph and chart code/tests |
| SCORE-05 | Explain disabled score/ranking without enabling it | Implemented | UI gate explanation; G2 remains open |

## v0.5.1 requirement status
| ID | Requirement | Status | Evidence |
|---|---|---|---|
| REL-051 | Scan external GRIB directory only after explicit user input | Implemented | Startup regression asserts `scan_folder` is not called; no monitor thread |
| MAP-051 | Black, larger weather labels and arrows | Implemented; visual laptop check pending | Canvas constants/styles and JS syntax check |
| UX-051 | Isolate direction/evidence regions; hide left pane only; move low-priority controls to pane bottom | Implemented; visual laptop check pending | DOM order and collapsed-layout regressions |
| REP-051 | Progressive black track, one-minute black wind-from barbs, speed, UTC jump and log tooltip | Implemented; copied-log visual check pending | Replay source checks and indexed-field API |
| TILE-051 | Avoid incorrect exact-scale tile omission | Implemented for selection; real KAP viewport pending | Adjacent different-scale coverage regression |
| DOC-051 | Explain scan cost and separate confirmed behaviour from reload inference | Implemented | README, release notes, known issues and verification record |
