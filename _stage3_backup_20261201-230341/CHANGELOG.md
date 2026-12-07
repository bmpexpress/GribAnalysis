# Changelog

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
