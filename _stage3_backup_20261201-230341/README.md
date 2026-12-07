# Nightjar Weather Comparison

Local-first browser application for importing GRIB2 forecasts, caching permitted marine observations, showing both on an offline map, and comparing forecast wind with measured wind at a selected station.

This repository is the **first agreed milestone**, not the complete brief. It deliberately does not score/rank models, connect to Expedition, read a live boat stream, blend/export GRIBs, use UKV, or support GRIB1.

## What works in v0.1.2

- Imports GRIB2 files by drag-and-drop and can scan a configured folder.
- Dependency-free decoder for regular latitude/longitude grids using GRIB2 packing templates 5.0, 5.3 and 5.4.
- Tested against the supplied AROME, ICON-D2 and Copernicus NWS samples; unsupported inputs report a specific error.
- Offline Natural Earth basemap with pan, zoom, reset, **Fit selected**, individually selectable/highlighted GRIB extents and cached station markers.
- Valid-time previous/next/play/slider controls that draw decoded U/V wind vectors or scalar field values for the selected forecast and time.
- Marine Institute IWBNetwork connector for M2, M3 and M5 via its documented ERDDAP CSV interface.
- SQLite observation cache; the app remains usable when the feed or internet is unavailable.
- Station wind-speed chart against all loaded forecasts for 3, 6, 12, 24 or 48 hours.
- Day/night modes, session settings, local diagnostics and explicit complete shutdown.
- Localhost-only service; no telemetry, cloud storage or credentials.

## Target computer

Microsoft Surface Pro 12-inch (1st Edition), Qualcomm Snapdragon, ARM64, Windows 11 Home build 26200, approximately 16 GB RAM. The code uses only Python's standard library at runtime, avoiding native GRIB dependencies that may be unavailable on Windows ARM64.

## Install on the Surface

1. Install **Python 3.12 for Windows ARM64** from python.org. Select the option to install the `py` launcher.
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
2. Click **Refresh** in Station status. If online, M2/M3/M5 records are cached. If not, an offline warning appears and prior cache is retained.
3. Click a station marker or station card to open the wind comparison.
4. Optionally enter a local GRIB folder path and click **Scan**. The path is restored on restart.
5. Use **Save diagnostic** if something fails. Reports remain under `%LOCALAPPDATA%\NightjarWeather\reports`.

## Tests

```powershell
$env:PYTHONPATH = "$PWD\src"
py -3.12 -m unittest discover -s tests -v
```

To re-run the supplied-file integration check without copying private data into Git:

```powershell
$env:NIGHTJAR_SAMPLE_DIR = "C:\path\to\supplied\samples"
py -3.12 scripts\verify_supplied_samples.py
```

## Data and safety

- Imported copies and the SQLite cache are stored under `%LOCALAPPDATA%\NightjarWeather` by default and are ignored by Git.
- The service binds to `127.0.0.1` only.
- It never opens, modifies or connects to Expedition. `expedition_log.py` only inspects an explicitly supplied copy and is not wired into the app.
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
