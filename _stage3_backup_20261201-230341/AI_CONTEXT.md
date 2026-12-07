# AI Context

## Product intent

Nightjar Weather helps a navigator compare loaded GRIB forecasts with observations while preserving human judgement. Expedition remains the navigation/routing application and must not be modified or disrupted.

## Baseline

- Version: 0.1.2; milestone one interactive map and decoded valid-time patch.
- Target: Windows 11 ARM64 Surface Pro, 16 GB RAM, mouse-first 1080p UI.
- Runtime: Python 3.11+ standard library, local HTTP server, vanilla HTML/CSS/JS, SQLite.
- Time storage: UTC ISO 8601. Display: browser's UK local time by default.
- Default wind unit: knots; direction: degrees true; pressure: hPa; temperature: Celsius.
- Repository already has its own `.git`; never replace or recreate it.

## Approved scope now

GRIB2 import, offline map, cached public station observations, and forecast-versus-measured wind chart. AROME, ICON-D2 and Copernicus NWS samples are the acceptance inputs. UKV is deferred and GRIB1 is out of scope.

## Approval gates

Do not implement model scores/ranking, live/copied Expedition integration beyond inspection, boat wind conversion, blending/export, C-MAP access, AIS weather, GPX route logic or AI advice without a new explicit approval. Do not write to Expedition files, database, configuration or network connections.

## Design rules

- Prefer zero/native-free dependencies for ARM64 reliability.
- Keep providers, storage, GRIB parsing and UI separable.
- Unsupported data must be visible with a reason, not silently skipped.
- Never present cached data as current; preserve provider timestamps.
- Keep diagnostics local and omit exact imported-file paths from exported reports.
- Add tests and update `CHANGELOG.md`, this file, and requirement status for each behaviour change.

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
