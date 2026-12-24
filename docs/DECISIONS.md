# v0.7.9 decisions
- The UKV download uses the current map view, as decided by the owner. There is no separate area setting.
- Charts are prepared in separate processes, because Python threads would share one core. They run at low priority and end with the app.
- The boat's score is kept apart from the station agreement: it covers one moving position, and its number of readings differs.
- One boat reading a minute is scored: the last in each minute.
- After a page closes, the app waits eight seconds. A reload or another open tab asks for data within that time and keeps it running.

# v0.7.8 decisions
- Boat wind is compared as ground wind only. Older water-wind readings are left out, not converted, because their current was not stored.
- Charts are cut into tiles in Python instead of moving to a native application. Memory is limited in the page.
- Overall agreement gives each common station equal weight, so a station that reports often does not dominate.
- Removing a forecast is not remembered against its folder; an explicit scan adds it again.

# v0.7.7 decisions
- Store decoded fields in a small purpose-made cache rather than NetCDF: single fields load in milliseconds and reading needs no native library.
- Add NumPy and h5py. Both publish Windows ARM64 packages, and decoding large files in pure Python was unacceptably slow. The app still runs without them.
- Remove a decoded cache when its last valid time is more than 72 hours old.
- Delete only files the app itself created as pickle caches or GRIB backups; leave the `imports` folder alone.
- Download UKV only when asked, never on a timer.

# v0.7.0 decisions
- Keep map-first startup and split Basemap, Log Replay and Expedition Sources into separate windows.
- Permit multiple visualisations per variable rather than one style selector.
- Treat interpolation as display-only and preserve native point values for readout.
- Determine Expedition health from data freshness, not merely an open socket.
- Do not guess an Expedition TCP port or manufacture missing gust/current fields.

# Historical v0.6.2 decisions

1. **Map first:** the map is the only permanent workspace surface; task controls do not consume fixed columns or rows.
2. **Windows, not panes:** forecasts, sources, stations, live data, analysis/scoring and meteogram are independent in-workspace windows that can be hidden, moved and resized.
3. **Visible scoring entry point:** retain the approved common-overlap formula but expose it through a clearly labelled **Scoring matrix** action.
4. **Edge-dock transient overlays:** GRIB layer controls stay attached to the map's upper-right edge and minimise to a compact header.
5. **Separate plots:** wind speed and true wind direction remain independent analysis regions; the meteogram is a separate window.
6. **Remove the histogram:** speed-error evidence remains available through MAE, RMSE, bias, scores and tooltips; the unexplained distribution graphic is removed rather than relabelled.

# v0.6.1 decisions

1. **Read-only Expedition first:** support receive-only TCP and log tail, with no automatic probing or writes.
2. **Discrete-location ranking:** stations and the live boat are ranked separately; no regional averaging is introduced.
3. **Common overlap only:** rank metrics use the timestamp intersection across eligible models. Full non-ranking evidence remains visible.
4. **Transparent linear score:** user-selected MAE and MAAE limits define 0; zero error defines 100. Average available components and expose component scores.
5. **Do not reverse engineer encrypted UKV:** identify `grbenc01` precisely and require a standard GRIB2 export. Support normal UKV GRIB2 as UKV.
6. **Preserve map geometry:** choose equal geographic scaling with local longitude correction rather than filling the canvas by distortion.

# Decision register

| Decision | State | Rationale |
|---|---|---|
| Local browser UI on loopback | Implemented for milestone one | Lowest overhead and no embedded-browser packaging dependency |
| Python standard-library runtime | Implemented | Native-free and readily testable on Windows ARM64 |
| Custom bounded GRIB2 decoder | Implemented | Supplied standard samples all use regular lat/lon and template 5.3; unsupported templates fail visibly |
| Natural Earth offline basemap | Implemented | Public-domain, bundled and independent of C-MAP or tile services |
| Marine Institute first provider | Implemented | Documented ERDDAP interface and useful Irish Sea/southern approaches coverage |
| Met Office marine provider | Deferred to next provider increment | Add after exact bucket object selection and live target-hardware check |
| Closing browser guarantees process exit | Partially unresolved | Page-close beacon implemented but abrupt termination cannot be guaranteed by a normal browser; dedicated desktop shell remains an option |
| Model score | Awaiting approval | Must define tolerances, matching, stale limits, evidence minimums and variable weights first |
| Boat integration | Awaiting approval | Copied log format is known; safe access and wind-reference method are not yet approved |


## D-008 — Add NDBC as the first Channel-area provider in v0.2.0
**Decision:** Add NOAA NDBC realtime2 standard-meteorological files for UK Met Office stations 62103 (Channel Lightship) and 62107 (Sevenstones Lightship), with no credentials or paid dependency.

**Evidence and limits:** NDBC documents direct HTTP retrieval of flat realtime files. Station pages identify both stations as UK Met Office owned/maintained. Data are free to retrieve, supplied without a service guarantee and must retain provenance. Coverage improves the central/western Channel and approaches but is not a dedicated Solent station network. Live provider success must still be confirmed on the trial laptop because the build environment can block outbound requests.

**Rules:** isolate each request, convert m/s to knots, preserve source timestamps, retain cache on all failures, and show missing variables rather than inventing them.

## D-009 — Official OpenSeaMap downloads first; fallback retained
**Decision:** For weather-analysis context, assess official OpenSeaMap offline chart downloads before GSHHG, EMODnet or locally rendered OSM extracts. Do not bulk-fetch public tiles. Keep Natural Earth as the fallback unless an exact package passes coverage, terms and alignment checks.

**Official offering reviewed:** OpenSeaMap advertises roughly 300 offline folios in KAP, WCI, PNG, JPR and CAL formats. Its download-layer design exposes package polygons and metadata including format, date, size and download URL. The official documentation's Gulf of Biscay metadata example spans approximately 40.98–55.78°N and 11.25°W–0°, which geometrically includes the Solent, western English Channel/approaches and much of the Irish Sea, but the example is dated 2016 and does not prove a current downloadable package or internal detail. A Europe-wide Garmin vector package is also advertised, but Garmin IMG is not a supported Nightjar browser/canvas format.

**Coverage result in required priority:**
1. **Solent:** no named, current official folio with package file and reusable calibration was verified.
2. **English Channel and approaches:** a historical Gulf of Biscay package footprint suggests broad coverage, but current availability/detail was not verified.
3. **Irish Sea:** the same footprint reaches the area, but current detail/package availability was not verified.

**Licensing/attribution:** OpenSeaMap states OSM/OpenSeaMap database data are ODbL and chart tiles are CC BY-SA 2.0; its resource page also lists donated and third-party layers. Therefore each actual package still needs its own metadata/notices checked, visible OpenStreetMap/OpenSeaMap attribution, and share-alike handling where applicable. A general project statement is not treated as proof that every bundled layer can be redistributed unchanged.

**Alignment/offline result:** KAP/PNG-family raster folios need package calibration and projection handling. The current canvas is longitude/latitude, whereas public slippy tiles are Web Mercator. Direct display without reprojection would risk weather-overlay misalignment. The official packages are intended for offline use, but none was integrated because no exact current package passed all checks. This is a reported coverage/licensing/technical gap, not permission to scrape tiles. Natural Earth remains active.

## D-010 — Mean wind and gust controls belong to Stage 4
The current GRIB presentation can fall back between U/V wind and scalar gust fields at different available times. The corrected design is explicit overlays at one selected valid time: sustained/mean wind vectors or speed shading plus independently selectable gust shading/contours. Implement and verify this in v0.4.0, not as part of observation-provider work.


## D-011 — Use external OpenSeaMap KAP charts in Stage 4A
The located packages include actual calibrated BSB/KAP charts and package `info.txt` notices. Nightjar may read them from the user-selected external folder for weather analysis, generate only a local-state browser derivative, show OpenStreetMap/OpenSeaMap attribution, and retain the Natural Earth fallback. Do not copy the packages into Git, bulk-fetch public tiles, or describe them as navigation charts.

## D-012 — First additional feed is Aviation Weather Center METAR
Use the documented, credential-free NOAA Aviation Weather Center machine API for Southampton Airport (EGHI) and Bournemouth Airport (EGHH). It supplies Solent-area land/airport context with UTC wind, gust, pressure and temperature. Poll each station independently and keep the existing cache/freshness/failure rules. This does not authorise scraping Windycator, WeatherFile, AuraWind or Netweather, and airport exposure must remain visible when interpreting forecast error.

## D-013 — v0.4.1 provider additions and permission boundary
Add EICK, EGJB, EGJJ and EGHE through the already approved, documented worldwide Aviation Weather Center METAR API. Add Valentia Observatory and Roches Point through Met Éireann's published JSON resources under CC BY 4.0, preserving attribution, source limitations and local-time-to-UTC conversion. Do not add Bramblemet, Chimet, Sotonmet, Cambermet, Emsmet or WeatherFile station downloads until machine access and local-cache reuse are confirmed. AuraWind, Windycator and Netweather remain discovery aids, never scraped sources. An unverified Met Office marine object is not added.

## D-014 — Content fingerprints and non-destructive forecast selection
Treat source path plus SHA-256 as the GRIB version identity. Re-decode changed content even under the same filename; persist the last verified external copy under local app state for labelled fallback after a failed replacement. Group by persisted ingestion batch and label the known timestamp **Imported at** unless an authoritative download timestamp becomes available. File and batch exclusion is persistent, visible and non-destructive.

## D-015 — Multi-chart external basemap
Select-all is a local coverage index over user-supplied calibrated KAP files, not a downloader. Filter to the saved analysis area, choose detail by current map scale, retain skipped-tile diagnostics and crop at draw time. Keep originals outside Git, keep attribution and the weather-analysis-only warning, and fall back to Natural Earth offline.

## D-016 — Direction evidence without scoring
Add true-north wind-from direction to matched evidence using signed circular error and MAAE. Exclude calm, variable and missing direction explicitly without dropping a valid speed match. This is evidence presentation only and does not approve scoring or ranking.


## D-015 — Dashboard first, bounded I/O, serial decode
Start the loopback UI before GRIB/chart work. Cache decoded GRIBs by full fingerprint and KAP metadata outside Git. Use at most four hashing workers. Do not retain parallel CPU decoding until the target-laptop benchmark shows a repeatable responsiveness-safe gain.

## D-016 — Exact-time independent Stage 4B layers
Mean wind and gust are independent overlays sharing the selected valid time. Pressure, temperature, supported waves/currents, arrows/barbs, contours, pointer values and fixed-point meteograms use the same rule. Missing gust is an unavailable result, never permission to move the timeline.

## D-017 — Zero coverage is presentation-excluded, not deleted
A run with no usable matches remains in file/model/run inventory and can be re-enabled or inspected. It is omitted from comparison plots, legends and evidence metrics. Outside-grid and no-usable-match causes remain distinct. Scoring/ranking is still gated.

## D-014 — Persist copied-log replay outside the source
Use a local SQLite derivative keyed by source SHA-256. This keeps the Expedition copy read-only, bounds resident memory, makes start/restart deterministic and avoids introducing a live file handle. Reject a source that changes during indexing.

## D-015 — Qualify every ground-wind derivation
Prefer apparent wind plus true heading/GPS ground velocity; otherwise allow logged true wind plus set/drift. Both require a complete input set and return explicit conventions. Missing inputs produce no derived value.

## D-016 — Serialize the shared SQLite connection
The v0.4.2 AMD64 reports show cross-endpoint SQLite `InterfaceError`, but not stack traces. Treat concurrent connection use as a hypothesis. Serialize connection operations and whole scan/index mutations, then require a concurrent laptop soak before declaring the regression closed.

## D-017 — Diagnose viewport coverage from selected bounds
Do not use aggregate KAP coverage or a status-report empty tile payload to classify a blank map. Persist unchanged chart metadata, return actual selected bounds/scale/truncation and sampled gaps for the affected viewport, and retain Natural Earth fallback.

## D-018 — External GRIB scans are manual only
Do not enumerate the remembered folder at startup or on a timer. The owner's explicit **Scan now** action is the only trigger. Preserve full-content replacement detection and serial decode safety. Keep cache schema stable when the serialized representation is unchanged.

## D-019 — Meteorological replay barbs face the source
For `ground_direction_deg` expressed as true-north wind-from, the shaft vector from the boat is `(sin(direction), -cos(direction))` in canvas coordinates. Do not add 180 degrees. Sample one eligible barb per elapsed minute and never draw future track/barbs.

## D-020 — Coverage before exact chart scale
The viewport may combine adjacent KAP scale denominators when exact-scale selection leaves sampled gaps. Select new coverage before centre proximity, retain the 24-tile safety cap, draw broad before detail and keep Natural Earth fallback plus diagnostics.
