# Historical v0.6.1 verification record

Superseded as the current release record by `V062_VERIFICATION.md`. The results below remain the immutable v0.6.1 baseline for the v0.6.2 interface update.

Date: 4 December 2026

## Baseline
- Canonical OneDrive-synced repository: `Documents/99. MISC personal/Sailing/2026 - Nightjar/Grib Analysis App/Github/GribAnalysis`.
- Downloaded baseline identified itself as v0.5.1 and passed 60/60 tests before modification.

## Implemented
- Live Expedition TCP/log-tail read-only acquisition and moving boat observation.
- Common-overlap MAE/MAAE agreement scoring, component scores, rank and Actual/Ranking toggle.
- 3/6/12/24-hour location comparison (48 hours retained).
- Aspect-preserving map projection and compact interface refinement.
- Standard UKV GRIB2 labelling; explicit encrypted `grbenc01` detection.
- Mandatory project/documentation records updated.

## Automated result
- `PYTHONPATH=src python3 -m pytest -q`: 63 passed.
- `python3 -m py_compile src/nightjar_weather/*.py`: passed.
- `node --check src/nightjar_weather/web/app.js`: passed.
- Exact supplied UKV sample: correctly identified as encrypted Expedition package with standard-GRIB2 remediation.

## Pending user-environment checks
- Expedition 12.11.17 port/path, live data content, reconnect and non-interference.
- Surface/KAP visual aspect and chart-region QA.
- A standard UKV GRIB2 export, matched observations and ranking eligibility.
