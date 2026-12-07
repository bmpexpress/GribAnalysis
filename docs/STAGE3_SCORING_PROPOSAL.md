# v0.6.1 scoring decision (implemented)

The approval gate is resolved by the user's direction: ranking is per discrete station/live boat location and window, uses only overlapping matched observation timestamps, and exposes adjustable MAE and MAAE limits. For error `e` and selected zero-score limit `L`, component score is `max(0, 100 × (1 − e/L))`. Agreement is the mean of available speed and direction components. The UI always shows common sample count and retains actual values behind a toggle.

# Stage 3 worked scoring proposal - G2 review only

Status: **proposal; not approved or enabled**. Nightjar v0.3.0 exposes matched evidence, signed wind-speed bias, MAE, RMSE, sample count, coverage and exclusions. It does not calculate, display or use a 0-100 score and does not rank models.

## Evidence eligibility before any score

A candidate forecast sample must identify the forecast file, model, run time, valid time, level and station location. Units are normalised before comparison. The observation must have a provider timestamp and an eligible quality/freshness state. The station must fall inside the model grid, the observation must fall inside the forecast valid-time range, and the nearest forecast valid time must be no more than 90 minutes from the observation timestamp.

Proposed minimum for an overall score in a 3, 6, 12 or 24-hour window:

- at least 8 matched timestamps;
- at least 2 independent stations where the loaded model coverage permits it;
- at least 60% temporal coverage of the eligible observation timestamps;
- wind speed and circular wind direction both present; and
- no model is compared on an easier subset than another. A common matched set is required for ranking.

If any minimum is not met, display **Insufficient evidence**. Do not extrapolate missing variables, treat missing as zero error, or force a winner. Keep 48 hours as an analysis view, not an equivalent recent-performance ranking window.

## Proposed tolerances and variable weights

These are operational review values, not approved constants.

| Variable | Full-error tolerance | Proposed weight |
|---|---:|---:|
| Mean wind speed | 5 kn | 35% |
| Wind direction | 30 degrees circular error | 25% |
| Gust | 7 kn | 15% |
| Pressure | 3 hPa | 10% |
| Air temperature | 2 C | 5% |
| Significant wave height | 0.75 m | 10% |

For each matched sample, proposed variable skill is `max(0, 1 - absolute_error / tolerance)`. Wind-direction error is `min(abs(forecast - observed), 360 - abs(forecast - observed))`, producing 0-180 degrees and handling north correctly. Calculate signed bias separately; never hide a persistent over- or under-forecast inside a composite score.

## Spatial and temporal weighting proposal

- First average samples within each station so a high-frequency station cannot dominate.
- Then weight stations equally unless the owner approves an operational relevance weighting.
- Within a window, use a simple recency half-life equal to half the selected window: 1.5, 3, 6 or 12 hours for the 3, 6, 12 or 24-hour views.
- Apply identical eligible station/timestamp sets to every model being ranked.
- Show effective sample size and coverage alongside any future score.

## Worked example

For an illustrative 12-hour common set, suppose the variable skill averages after matching and recency weighting are:

| Variable | Skill | Weight | Contribution |
|---|---:|---:|---:|
| Mean wind speed | 0.60 | 35 | 21.0 |
| Circular wind direction | 0.70 | 25 | 17.5 |
| Gust | 0.50 | 15 | 7.5 |
| Pressure | 0.80 | 10 | 8.0 |
| Air temperature | 0.75 | 5 | 3.75 |
| Significant wave height | 0.40 | 10 | 4.0 |
| **Illustrative total** |  | 100 | **61.75 / 100** |

This worked total is only a method demonstration. Nightjar must not calculate or display it until the owner approves G2, including tolerances, weights, evidence minimums, recency handling and the set of eligible variables.

## Missing variables and uncertainty

A missing variable does not silently redistribute its weight. Proposed options for G2 are either: (A) require all core variables and withhold the overall score, or (B) display a clearly labelled partial score with the achieved weight denominator and prohibit ranking against fuller evidence. Option A is recommended for the first ranked release.

For uncertainty, report per-variable spread, station count and effective sample size. The preferred later implementation is a station-block bootstrap interval so repeated timestamps from one station are not treated as independent. Withhold ranking when model intervals substantially overlap or when the evidence minimum is not met. Label any winner as **best match to recent evidence**, never as guaranteed future skill.

## G2 decision checklist

Approval must explicitly cover: tolerances, weights, required variables, minimum timestamps/stations/coverage, 90-minute matching tolerance, recency half-life, common-set rule, missing-variable policy, uncertainty interval and exact wording of score/ranking labels.
