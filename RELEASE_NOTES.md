# Nightjar Weather v0.7.0 release notes

## Delivered
- **Map-first tool separation:** Forecasts, Forecast Layers, Basemap, Live Weather, Comparison/Scoring, Fixed Point Forecast, Log Replay and Expedition Sources are distinct on-demand tools.
- **Multiple forecast overlays:** map several GRIB models/runs together; choose variables and any combination of heatmap, contour, arrow or barb displays per forecast.
- **Continuous displays:** visual interpolation fills heatmap/contour coverage between native nodes. Wind/current vector surfaces interpolate U/V components rather than direction degrees.
- **Legends and barbs:** quantitative layer scales show range and units. Barbs use 5 kn half barbs, 10 kn full barbs and 50 kn pennants.
- **Forecast and live controls:** forecast groups can be hidden; Live Weather has direct refresh; comparison Y-axis scale can be dragged and reset to Auto.
- **Fixed Point Forecast:** predicted wind speed and true wind direction are explicit, separate plot regions.
- **Expedition:** top-bar freshness uses the last actual received data message. Expedition Sources shows TWD, TWD Gust, TWS, TWS Gust, current rate and current set only when supplied; absent values show `—`.
- **Log Replay:** copied boat-log replay is a standalone window and remains read-only.

## External acceptance gates
- Enter the actual Expedition 12.11.17 TCP port before a live TCP trial.
- Validate field mapping, reconnect and non-interference onboard with the real Expedition stream.
- Encrypted `grbenc01` UKV remains unsupported; use standard UKV GRIB2.
