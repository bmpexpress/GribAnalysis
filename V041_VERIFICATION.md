# Nightjar Weather v0.4.1 verification

Date: 2 December 2026 (UTC)

## Installed scope target
This record belongs in the existing OneDrive-synced `GribAnalysis` repository. A copied/staged tree is not installation; the handover must verify the remote repository after replacement.

## Corrected station baseline
Bryn confirmed all seven v0.4.0 stations loaded correctly: M2, M3, M5, Channel Lightship 62103, Sevenstones Lightship 62107, Southampton EGHI and Bournemouth EGHH. v0.4.1 treats those seven as a regression baseline, not a reproduced defect.

Added through verified supported/licensed feeds: Cork EICK, Guernsey EGJB, Jersey EGJJ, St Mary's EGHE, Valentia Observatory and Roches Point. Bramblemet, Chimet, Sotonmet, Cambermet, Emsmet and WeatherFile station-data access are awaiting machine-feed/caching permission. AuraWind, Windycator and Netweather are discovery aids only; no public-map scraping or paid access was added. No exact supported Met Office marine endpoint/caching grant was verified.

## Actual revised GRIB results

| File | Bytes | SHA-256 | Product/run UTC | Decode | UTC valid range | Container time |
|---|---:|---|---|---:|---|---:|
| `arome_0_025.2026-12-02T03-00-00Z.grb2` | 47,934,779 | `e0becb7455d05fdd3a834fd5f27a0248bdc93881b8bed50e67afd968f4e02c20` | AROME 02 Dec 03Z | 413/413 | 02 Dec 03Z–04 Dec 06Z | 67.305 s |
| `arpege_0_1.2026-12-02T00-00-00Z.grb2` | 5,888,149 | `76f55ea8bfecc307db1df0b8d0a7557db9ee7a78ab02ac07f5189776874a45b5` | ARPEGE 02 Dec 00Z | 719/719 | 02 Dec 00Z–06 Dec 06Z | 3.818 s |
| `ecmwf_0_25.2026-12-01T12-00-00Z.grb2` | 643,712 | `957b6a2f98b27c700ae1ce0b86c55462de2fed124f158f4173915f3e303c62f4` | ECMWF 01 Dec 12Z | 384/384 | 01 Dec 12Z–11 Dec 12Z | 0.395 s |
| `icon_eu.2026-12-02T00-00-00Z.grb2` | 13,386,553 | `930462675acd0dcff0844c87bcf217a79bc5b4b33ddacfe1c9ae5c524b20a243` | ICON-EU 02 Dec 00Z | 650/650 | 02 Dec 00Z–07 Dec 00Z | 5.693 s |
| `mfwam_arome_0_025.2026-12-02T00-00-00Z.grb2` | 24,768,366 | `8292eaf7e4a366763cef96dbe18d45826380c39cefbfa7cde3d7a93dafe69932` | MFWAM-AROME 02 Dec 00Z | 378/378 | 02 Dec 01Z–03 Dec 18Z | 40.667 s |
| `myocean_ibi.2026-12-01T00-00-00Z.grb2` | 30,255,840 | `6586f2d06ccef2d610c4b5e5a691f73277015a54668daf33c53706c9829af6bb` | Copernicus IBI 01 Dec 00Z | 480/480 | 01 Dec 00Z–10 Dec 23Z | 66.225 s |

All fields decoded and no warnings were produced. The current supplied set does **not** reproduce a GRIB decode/load failure. v0.4.1 nevertheless fixes same-name replacement identity/failure handling and product labels. If the trial still fails, Bryn must provide the exact filename, whether it replaced an older same-name file, the per-file scan line and the visible behaviour.

## Actual KAP checks
Select-all indexed the three representative Solent charts and all three intersected analysis bounds `[-3,49,1,53]`:

| File | SHA-256 | Raster | Bounds W,S,E,N | Scale | PNG bytes | First decode |
|---|---|---:|---|---:|---:|---:|
| `L10-336-504-16-16_10.kap` | `5a423c8c1d1c5ea56a28a5775238703ae36aad190df685f6556b87ea05332094` | 4096×4096 | `-2.812500,48.922499,2.812500,52.482780` | 1:263,906 | 5,317,756 | 6.733 s |
| `L12-1368-2032-16-8_12.kap` | `6d4d2048c1993f75fd465a30c522bf3609b0ff8f0168ca365c1735f139ae4da0` | 2048×4096 | `-1.406250,50.289339,-0.703125,51.179343` | 1:67,914 | 1,518,611 | 2.043 s |
| `L14-5488-8120-16-16_14.kap` | `4a898bd577adabfdafa03a6b9e4441fd6c49fcfa0a6b6b7918f736f84b761cbf` | 4096×4096 | `-1.582031,50.736455,-1.230469,50.958427` | 1:17,060 | 4,118,368 | 5.143 s |

Combined intersecting coverage was `[-2.8125,48.922499,2.8125,52.48278]`. Full two-package indexing, seam panning, overlay alignment and responsiveness remain laptop-only.

## Automated and static checks
- 36/36 Python tests passed: all 30 v0.4.0 regressions plus six v0.4.1 tests.
- Python compilation passed for all source and test files.
- JavaScript syntax passed for `app.js` and `chart_axis.js`.
- Same-name changed/failed replacement, retained backup, persistent file/batch exclusion, direction wrap/MAAE, seven-station regression, Met Éireann UTC conversion and select-all KAP intersection tests passed.
- Actual six-file GRIB decode and three-chart KAP index/decode passed.

## Live refresh check
A separate refresh attempted all 13 stations. Every request returned HTTP 403 with `Request blocked by sandbox policy`; zero rows were received. This verifies independent per-station diagnostics but is not live-feed acceptance and does not contradict Bryn's successful seven-station trial. Live refresh for all 13 is a laptop-only check. Cache-retention paths remain covered by automated tests.

## Laptop-only checks
- Verify the OneDrive-synced repository contents/version after sync and launch it directly.
- Full Channel and Northern Atlantic Select-all index, seam/zoom detail, visual station/GRIB alignment, first-decode responsiveness and offline restart.
- Real same-name GRIB successful replacement, then failed replacement/previous-copy label.
- Online refresh of all 13 stations, then offline restart retaining readings.
- Saved station filters/collapse state and GRIB file/batch exclusions after restart.
- ARM64 timing, memory and responsiveness for the largest GRIBs/full KAP library.

## Changed files
`AI_CONTEXT.md`; `CHANGELOG.md`; `Known_Issues.md`; `README.md`; `STAGE4A_VERIFICATION.md`; `V041_VERIFICATION.md`; `pyproject.toml`; `docs/ARCHITECTURE.md`; `docs/DECISIONS.md`; `docs/REQUIREMENTS.md`; `docs/SAMPLE_DATA_FINDINGS.md`; `docs/TEST_PLAN.md`; `docs/USER_GUIDE.md`; `src/nightjar_weather/__init__.py`; `src/nightjar_weather/grib2.py`; `src/nightjar_weather/providers.py`; `src/nightjar_weather/server.py`; `src/nightjar_weather/web/app.js`; `src/nightjar_weather/web/index.html`; `src/nightjar_weather/web/styles.css`; `tests/test_v041.py`.
