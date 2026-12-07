# v0.7.0 verification record

Date: 4 December 2026

## Scope
- Multi-forecast model/variable/visualisation controls, group visibility, legends and interpolated displays.
- Separate Basemap, Log Replay and Expedition Sources windows.
- Fixed Point Forecast wind speed/direction repair, Live Weather refresh and draggable comparison Y-axis.
- Expedition source values and data-freshness indicator.
- v0.6.2 cold-load `resizeFrame` regression retained.

## External validation still required
- Supply the actual Expedition 12.11.17 TCP port.
- Validate live fields, reconnect, stale timing and non-interference against the onboard Expedition instance.
- Use standard UKV GRIB2; encrypted `grbenc01` remains unsupported.

## Automated result
- `PYTHONPATH=src python3 -m pytest -q`: **78 passed**.
- `python3 -m py_compile src/nightjar_weather/*.py`: passed.
- `node --check src/nightjar_weather/web/app.js`: passed.
- Static UI audit: 128 unique IDs, 92 JavaScript ID selectors, no duplicate IDs and no missing selector targets.
- Local HTTP smoke test: v0.7.0 status, HTML/JavaScript/CSS assets, Expedition live-value envelope and all tool-window markers verified.

## Visual/manual status
- Source-level layout review confirms map-first startup and all windows default closed.
- A real browser/onboard acceptance pass remains required for drag/resize geometry, canvas interpolation appearance, normal Windows scaling and live Expedition data.