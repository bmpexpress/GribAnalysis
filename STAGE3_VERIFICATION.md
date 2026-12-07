# Nightjar Weather v0.3.0 verification record

Date: 1 December 2026 (UTC)

## Stage 2 acceptance closure

Bryn confirmed that all Stage 2 acceptance checks passed except Expedition non-interference. Stage 2 is marked **complete**. The Expedition check is **deferred, not passed**, because Bryn cannot currently access Expedition. It is carried to a later version and does not block Stage 3.

The live station confirmation covers Channel Lightship 62103 and the station called “seven sisters” in feedback. The configured identity was checked and is **Sevenstones Lightship 62107**.

## v0.3.0 implemented checks

- 23 Python automated tests passed.
- JavaScript syntax passed for `app.js` and `chart_axis.js`.
- Python byte-code compilation passed for all application modules.
- Local server smoke test passed: v0.3.0 status, five station definitions, static page, adaptive-axis module and clean shutdown.
- A 3-hour station window excludes a five-hour-old reading; a 6-hour window includes it.
- Axis tests confirm width-adaptive tick density/step and UTC date/time formatting.
- Evidence tests confirm actual observation timestamps, UTC window bounds, run/file identity, signed/absolute wind error, bias, MAE, RMSE, sample count and coverage.
- Tests confirm no score/ranking field and an explicit G2-required status.
- External basemap tests confirm recursive image discovery, explicit bounds, traversal rejection and no copy into Git or app state.

## Manual checks still required for v0.3.0 trial

These are Stage 3 release checks, not remaining Stage 2 acceptance:

1. In the browser, switch 3/6/12/24/48-hour windows and confirm both observations and x-axis labels change.
2. Drag all three splitters and resize the browser; confirm chart labels remain readable and the map redraws.
3. Load the actual local basemap imagery, enter verified geographic bounds, and confirm crop/alignment against station markers and GRIB corners while offline.
4. Review the worked scoring proposal. Do not enable a 0-100 score or ranking until G2 is approved.

The Expedition non-interference check remains deferred to a later version and is not included in the v0.3.0 browser trial.
