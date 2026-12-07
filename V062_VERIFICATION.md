# v0.6.2 verification record

Date: 4 December 2026

## Baseline
- Canonical OneDrive-synced repository: `Documents/99. MISC personal/Sailing/2026 - Nightjar/Grib Analysis App/Github/GribAnalysis`.
- Downloaded baseline identified itself as v0.6.1 and passed 63/63 tests before the v0.6.2 interface changes.

## Implemented
- Map-first startup with no persistent menu or analysis pane.
- Draggable, resizable, hideable windows for forecasts/basemap, Expedition inputs, stations/refresh, live weather, analysis/scoring and the fixed-point meteogram.
- Direct **Scoring matrix** toolbar entry point.
- Minimisable GRIB overlay panel at the upper-right map edge.
- Separate live weather table, wind-speed plot, circular true-wind-direction plot and fixed-point meteogram.
- Speed-error distribution plot and renderer removed.
- Runtime and package metadata incremented to 0.6.2; release notes, AI context and project documentation updated consistently.

## Automated result
- `PYTHONPATH=src python3 -m pytest -q`: 68 passed.
- `python3 -m py_compile src/nightjar_weather/*.py`: passed.
- `node --check src/nightjar_weather/web/app.js`: passed.
- Static UI validation found no duplicate IDs and no JavaScript selector that lacks a matching HTML element.

## Pending user-environment checks
- Surface/Windows browser visual QA at the normal display scaling: full-map coverage, geographic proportions, window bounds and resize behaviour.
- Open/drag/resize/close each window and verify the map remains responsive underneath.
- Confirm the edge-docked GRIB overlay panel does not obstruct the map centre.
- Select a station and verify wind speed and direction never overlap; pin a map point and verify the meteogram is separate.
- Previously pending v0.6.1 Expedition, standard UKV GRIB2 and KAP visual checks remain pending until run in the user environment.