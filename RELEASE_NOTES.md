# Nightjar Weather v0.7.9 release notes

- Charts appear sooner and sharper, and are prepared in the background.
- The UKV download covers only the current map view. Stations and boat positions outside that view cannot be compared with it.
- The boat's track is drawn on the map and scored against the forecasts, separately from the stations.
- Reloading the page no longer stops the app.
- GRIB2 packing template 5.2 is supported.

No new requirements. After the first start with a chart folder, the app prepares charts in the background for a while. See `CHANGELOG.md` and `Known_Issues.md`.

# Nightjar Weather v0.7.8 release notes

Boat scores from v0.7.7 and earlier compared wind over the water with forecast wind over the ground. They should not be relied on. v0.7.8 scores Expedition's ground wind and leaves the older boat readings out.

- Charts use much less memory.
- Fixed Point Forecast shows every mapped model, including currents.
- Overall agreement for each forecast across all common stations.
- Boat symbol pointing along the heading, and a calculated gust.
- Buttons to stop the Expedition and station connections and to remove a forecast.

No new requirements. The first view of each chart is slower while its tiles are made. See `CHANGELOG.md` and `Known_Issues.md`.

# Nightjar Weather v0.7.7 release notes

Earlier versions decoded some GRIB files wrongly, including files of the kind Expedition saves. Scan your files again, and do not rely on comparisons or scores made from them with v0.7.6 or earlier.

- Forecasts load in the background and reopen quickly after a restart, without raw copies.
- Met Office UKV can be downloaded from the Forecasts window.
- The heatmap stays in place when the map moves, arrows point downwind and their number follows the zoom.
- Ten more weather stations, and Expedition's own network format as a live input.
- All tools are on the ribbon, with a loading symbol.
- Install the new requirements once: `python -m pip install -r requirements.txt`.

On first start the app deletes its own old GRIB cache and `grib-backups` copies. Original forecast files are not touched. See `CHANGELOG.md` for the full list and `Known_Issues.md` for what is outstanding.

# Nightjar Weather v0.7.1 release notes

The intermediate update adds native GRIB folder browsing, a manual GRIB file picker, and an option to scan only the newest run per model. It also adds a receive-only UDP listener for Expedition (local bind address and port), prevents automatic status updates from resetting unsaved source fields, makes Forecast Layers draggable and hideable, and replaces long toolbar labels with icons and hover titles.

A desktop folder chooser opens on the machine running the local Nightjar server; it may not work without an interactive desktop session. An Expedition UDP listener requires Expedition to transmit UDP datagrams to the configured machine/port; it does not perform a handshake or send data. Validate using real Expedition equipment before depending on the readings. The `grbenc01` encrypted UKV format remains unsupported.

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
