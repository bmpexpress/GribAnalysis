# Nightjar Weather v0.4.0 Stage 4A verification

Date: 2 December 2026 (UTC)

## Installed scope

- First permitted Solent-area feed: NOAA Aviation Weather Center METAR for Southampton Airport (EGHI) and Bournemouth Airport (EGHH).
- Selectable external BSB/KAP basemaps with automatic REF/KNP calibration, RLE decoding, local-state PNG cache, Mercator-aware drawing, visible attribution and Natural Earth fallback.
- Actual new external GRIB2 files accepted, decoded, identified and available to the existing forecast map/comparison paths.
- No public station-map or chart-tile scraping, no paid source, no reference asset copied into Git.
- Stage 4B overlays, score/ranking, live Expedition and blend/export are not included.

## Exact external inputs found

### GRIB2 in `Grib Analysis App/ref files`

| File | Bytes | SHA-256 |
|---|---:|---|
| `arpege_0_1.2026-12-02T00-00-00Z.grb2` | 5,888,149 | `76f55ea8bfecc307db1df0b8d0a7557db9ee7a78ab02ac07f5189776874a45b5` |
| `ecmwf_0_25.2026-12-01T12-00-00Z.grb2` | 643,712 | `957b6a2f98b27c700ae1ce0b86c55462de2fed124f158f4173915f3e303c62f4` |
| `icon_eu.2026-12-02T00-00-00Z.grb2` | 13,386,553 | `930462675acd0dcff0844c87bcf217a79bc5b4b33ddacfe1c9ae5c524b20a243` |
| `mfwam_arome_0_025.2026-12-02T00-00-00Z.grb2` | 24,768,366 | `8292eaf7e4a366763cef96dbe18d45826380c39cefbfa7cde3d7a93dafe69932` |

### KAP packages in `Grib Analysis App/ref files/basemap`

- `OSM-OpenCPN2-KAP-Channel-20240331-1854`: 713 distinct `.kap` files plus `info.txt` (714 entries, fully enumerated).
- `OSM-OpenCPN2-KAP-NorthernAtlantic-20240325-2026`: 782 distinct `.kap` files plus `info.txt` (783 entries, fully enumerated).
- Matching `.7z` archives were also present beside the extracted folders; Nightjar reads the extracted `.kap` files, not the archives.

Actual Solent-covering KAP files decoded and rendered:

| File | Raster | Calibrated bounds (W,S,E,N) | Scale | SHA-256 |
|---|---:|---|---:|---|
| `L10-336-504-16-16_10.kap` | 4096×4096 | `-2.812500, 48.922499, 2.812500, 52.482780` | 1:263,906 | `5a423c8c1d1c5ea56a28a5775238703ae36aad190df685f6556b87ea05332094` |
| `L12-1368-2032-16-8_12.kap` | 2048×4096 | `-1.406250, 50.289339, -0.703125, 51.179343` | 1:67,914 | `6d4d2048c1993f75fd465a30c522bf3609b0ff8f0168ca365c1735f139ae4da0` |
| `L14-5488-8120-16-16_14.kap` | 4096×4096 | `-1.582031, 50.736455, -1.230469, 50.958427` | 1:17,060 | `4a898bd577adabfdafa03a6b9e4441fd6c49fcfa0a6b6b7918f736f84b761cbf` |

The package notice identifies OpenStreetMap/OpenSeaMap data as ODbL and chart tiles as CC BY-SA 2.0, warns that the charts may contain errors, and states that they do not replace official charts. Nightjar shows attribution and “weather analysis only - not for navigation”.

## GRIB2 results

| Product | Decode | UTC valid range | Map times | First/middle/last map check |
|---|---:|---|---:|---|
| ARPEGE | 719/719 fields; 0 warnings | 2 Dec 00:00 – 6 Dec 06:00 | 103 | Wind layers rendered at all three checks. |
| ECMWF | 384/384 fields; 0 warnings | 1 Dec 12:00 – 11 Dec 12:00 | 65 | Initial precipitation layer and later wind layers rendered. |
| ICON-EU | 650/650 fields; 0 warnings | 2 Dec 00:00 – 7 Dec 00:00 | 93 | Wind layers rendered at all three checks. |
| MFWAM-AROME | 378/378 fields; 0 warnings | 2 Dec 01:00 – 3 Dec 18:00 | 42 | Significant-wave-height layers rendered at all three checks. |

A matched-path integration check used an EGHI UTC observation fixture at 2 Dec 06:00, inside the real files’ geographic and valid-time coverage. ARPEGE, ECMWF and ICON-EU each produced one eligible matched wind sample. MFWAM-AROME produced no wind match, as expected for a wave-only product. This verifies the comparison path but is not a claim that the fixture is a retrieved live reading.

## Checks passed

- 27/27 automated tests.
- Python compilation for source and tests.
- JavaScript syntax for `app.js` and `chart_axis.js`.
- Synthetic KAP calibration, palette, RLE row decoding and indexed-PNG byte check.
- Actual KAP decode to valid 8-bit indexed PNG for all three representative Solent charts; the zoom-14 output was visually inspected.
- KAP path traversal rejection and source-file preservation.
- Actual GRIB first/middle/last map layers and complete field counts.
- Forecast matching at EGHI using actual decoded atmospheric forecasts and a labelled observation fixture.
- Existing Stage 2/3 observation, cache, chart-window, layout and score-gating regressions retained.

## Unverified or blocked checks

- The official Aviation Weather Center source documents machine-to-machine METAR access, worldwide coverage, JSON output and request/rate limits. This sandbox blocked both live EGHI and EGHH requests with HTTP 403 `Request blocked by sandbox policy`. Live refresh must therefore be confirmed on the trial laptop; it is not marked passed here.
- Full graphical browser automation is not available in this container. Select/switch KAP charts and confirm station/GRIB alignment, responsiveness and attribution on Windows/Surface.
- Pure-Python import of the 24.8 MB MFWAM file is successful but slower than the smaller inputs. Record timing and responsiveness on the target Surface.
- No Stage 4B mean-wind/gust overlay acceptance, no live Expedition check and no scoring approval were attempted.

## v0.4.0 moved-GRIB-folder startup fix - 2 December 2026

The installed source files in the existing OneDrive-synced repository were updated in place; no staged update was described as installed. `Application.__init__` now contains the stale-path failure, records a startup diagnostic and allows the loopback server/browser UI to start. A successfully opened external folder remains persisted in the existing SQLite settings and is reused on restart. The UI exposes a replacement notice and **Use folder** action when no path is saved or the saved location is unavailable.

### Files updated
- `src/nightjar_weather/server.py`
- `src/nightjar_weather/web/app.js`
- `src/nightjar_weather/web/index.html`
- `src/nightjar_weather/web/styles.css`
- `tests/test_stage4a.py`
- `README.md`
- `docs/USER_GUIDE.md`
- `docs/ARCHITECTURE.md`
- `docs/TEST_PLAN.md`
- `CHANGELOG.md`
- `STAGE4A_VERIFICATION.md`

### Checks passed
- Clean constructor and real loopback HTTP startup with a persisted nonexistent GRIB directory; `/api/status` and `/` both returned HTTP 200.
- The stale saved path remained visible for diagnosis, while the UI replacement prompt and bounded `startup:grib_folder` diagnostic were present.
- Cached observation data and a non-default refresh setting survived the stale-path restart.
- A valid external folder was selected, persisted in the existing state database, automatically rescanned and reported available after a second application instance started.
- Startup with no saved folder requested selection without failing.
- 30/30 complete automated tests passed, including all prior Stage 2, Stage 3 and Stage 4A regressions.
- Python source/tests compiled successfully and `node --check src/nightjar_weather/web/app.js` passed.

## v0.4.1 follow-on note - 2 December 2026
Bryn corrected the trial record: all seven v0.4.0 stations loaded correctly, including the five pre-existing marine/lightship stations and the two airports. The earlier two-airports-only report is not a confirmed v0.4.0 defect. v0.4.1 preserves those seven as a regression baseline and adds only feeds with verified supported/licensed access. Revised-file, multi-chart, replacement, station-view and direction evidence is recorded in `V041_VERIFICATION.md`; this Stage 4A history remains unchanged otherwise.
