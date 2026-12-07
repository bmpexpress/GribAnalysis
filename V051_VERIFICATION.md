# Nightjar Weather v0.5.1 verification

Date: 2 December 2026 (UTC)

## Canonical baseline

The canonical target was the existing OneDrive-synced `GribAnalysis` repository under `Documents/99. MISC personal/Sailing/2026 - Nightjar/Grib Analysis App/Github/GribAnalysis`. Before editing, its runtime `__init__.py` and `pyproject.toml` both identified **0.5.0**. The Stage 5 source and documentation were modified between 18:05 and 18:12 UTC and `V050_VERIFICATION.md` was the latest verification record. The nearby `GribAnalysis_v0.4.2_backup_20261202` was older. No canonical source identified a release newer than 0.5.0, so implementing the explicit 0.5.1 target did not overwrite a newer cloud baseline.

The feedback label saying 0.5.2 and the screenshot saying Local v0.5.0 were treated as inconsistent context, not as authority to change the requested target.

## Implemented

- Preserved dashboard-first startup and kept `GRIB_CACHE_SCHEMA = 3`.
- Removed startup and timed external-GRIB scans. Only the explicit `POST /api/scan` action behind **Scan now** calls `scan_folder`.
- Added explicit status metadata showing manual scan mode.
- Made map weather labels and vector arrows larger and black.
- Added a high-specificity one-column collapse state so Hide Menu removes only the left pane and splitter.
- Moved External basemap and Supported in this build to the bottom of the left pane.
- Moved true wind direction and the histogram into independent full-width document-flow regions. Latest delta explanatory text has its own evidence note.
- Replay now draws only elapsed points, a black track, black one-minute ground-wind barbs, and a black current point.
- Replay playback advances against logged UTC at 1x, 10x, 60x, 300x or 900x; a UTC jump uses binary search in the current bounded payload or requests a new timeline.
- Replay map tooltip includes UTC, SOG, COG, heading, true/apparent wind, set, drift and derived ground wind when available.
- Wind-barb geometry uses the meteorological wind-from direction directly: from a boat position the shaft vector is `dx = sin(direction)`, `dy = -cos(direction)` in canvas coordinates. It does not add 180 degrees.
- Expanded the replay timeline response to include the indexed fields required by the tooltip.
- Replaced exact-scale/centre-only KAP truncation with capped, sampled-coverage selection that may combine adjacent scales, then fills spare slots by scale fit and draws broad charts before detailed charts.
- Added `tests/test_v051.py` and updated release, AI context, known issues, user guide, architecture, decisions, requirements and test plan without removing earlier history.

## Why a GRIB directory scan is slow

Confirmed code behaviour:

1. Enumerate the directory and stat each entry.
2. Open candidate files and check the GRIB header.
3. Read every complete candidate to calculate SHA-256, with at most four I/O workers.
4. For each candidate, restore the schema-3 disk cache or decode it serially.
5. For changed external content, retain a verified backup and persist inventory metadata.

Large files therefore require complete reads even when unchanged. OneDrive hydration, antivirus inspection and cold filesystem caches can add I/O delay, but those environmental contributions were not measured here.

The supplied diagnostics do not contain the cache decision trail needed to prove why the reported GRIBs reloaded. A version label by itself is not the cause in v0.5.1 because cache schema remains 3. A reload could instead follow a missing/inaccessible cache, changed fingerprint, earlier schema transition, source replacement or a prior scan failure; none is claimed as the confirmed cause of this report.

## Automated verification

- **60/60 Python tests passed**: all 55 v0.5.0 regressions plus five v0.5.1 tests.
- Python compilation passed for source and tests.
- `node --check` passed for `app.js`.
- HTML parsing passed for `index.html`.
- Text-source trailing-whitespace check passed.
- Startup regression constructs a configured GRIB directory, runs startup restore and proves `scan_folder` is not called.
- Adjacent KAP tiles at different scale denominators are both selected; sampled selected gaps are empty and fallback is false.
- DOM/source regressions verify progressive replay, one-minute sampling, black colour, wind-from geometry, speed/jump controls, tooltip support, isolated plot regions, dedicated delta note, pane ordering and map-only collapse.

## Startup check

Using an empty temporary state and polling `/api/status` from process start:

- v0.5.1, seven runs: **0.286–0.422 seconds**, median **0.351 seconds**.
- The downloaded canonical v0.5.0 snapshot under the same harness, five runs: **0.406–0.724 seconds**, median **0.479 seconds**.

This confirms that dashboard-first control flow is preserved in the container and that no automatic GRIB scan starts. It does not measure the owner's full KAP/replay restore or a manual GRIB scan on Windows.

## Files changed

Runtime/UI:

- `pyproject.toml`
- `src/nightjar_weather/__init__.py`
- `src/nightjar_weather/server.py`
- `src/nightjar_weather/replay.py`
- `src/nightjar_weather/web/index.html`
- `src/nightjar_weather/web/styles.css`
- `src/nightjar_weather/web/app.js`

Tests and records:

- `tests/test_v051.py`
- `README.md`
- `AI_CONTEXT.md`
- `CHANGELOG.md`
- `Known_Issues.md`
- `RELEASE_NOTES.md`
- `docs/ARCHITECTURE.md`
- `docs/DECISIONS.md`
- `docs/REQUIREMENTS.md`
- `docs/TEST_PLAN.md`
- `docs/USER_GUIDE.md`
- `V051_VERIFICATION.md`

Existing filenames and unrelated runtime files were preserved.

## Checks requiring the user's laptop

The following are not claimed as passed:

1. Actual KAP source coverage, skipped-chart intersection, PNG decode and browser alignment east of the Isle of Wight. The selection bug class is fixed and synthetically verified, but the external chart library was not available in the container.
2. Visual contrast/size of black labels and arrows over the owner's day/night basemaps.
3. Responsive browser layout at the owner's normal resolution, including menu-only collapse and non-overlap of speed/live/direction/histogram/evidence regions.
4. Copied-log replay visual density, one-minute barb placement, jump/speed behaviour and tooltip values against known Expedition rows and conventions.
5. Full GRIB/KAP cold/repeat time and peak/steady memory on AMD64 and ARM64.
6. Real OneDrive/antivirus same-name replacement and WinError 32 retry/retention.
7. Offline restart, touch/resize, provider refresh, shutdown and ARM64 acceptance.

Scoring/ranking, live Expedition/NavLink/instrument integration, blending/export, UKV and GRIB1 remain gated or out of scope.

## Cloud installation verification

After installation into the canonical OneDrive paths, all 19 changed/new files were downloaded again and compared with the tested working copy: **19/19 SHA-256 byte matches**. Final folder listings show the original canonical filenames, the new `tests/test_v051.py` and this verification record; transactional `__v050_backup_*` and `__v051_*` names were removed. Unrelated files and folders remain in place.
