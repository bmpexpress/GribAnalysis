# v0.7.9 quick guide
- **Charts:** when charts are being prepared, the top of the page shows progress. You can keep working; the area you are looking at is done first.
- **Met Office UKV:** move the map to the area you want, then select **Download latest**. Only that area is downloaded. Stations and boat positions outside it cannot be compared with the forecast.
- **Boat track:** in Live Boat Data, choose Off or the last 6, 24 or 48 hours.
- **Boat track agreement:** open the scoring matrix. The boat has its own table below the stations. **Show boat readings** opens the comparison for the boat.
- **Closing:** the app stops about eight seconds after its last page closes. Reloading the page is safe.

# v0.7.8 quick guide
- **Boat wind:** Expedition's TWS/TWD are over the water. Nightjar scores ground wind (GWD/GWS). In Expedition's Tx options, keep GWD, GWS, TWD, TWS, set, drift, heading, COG, SOG and position selected.
- **Boat symbol:** solid red points along the true heading; white with a red outline points along COG.
- **Calculated gust:** the highest ground wind of the last 10 minutes.
- **Fixed Point Forecast:** tick **Map** for each forecast, then click an empty map point. Dots are forecast times; dotted lines join wider gaps.
- **Overall agreement:** open the scoring matrix. No station needs to be selected. If no station is common to all forecasts, untick one that covers a different area.
- **Remove a forecast:** select × beside it. The file is not deleted, and **Scan now** adds it again. A UKV download exists only in Nightjar and must be downloaded again.
- **Stop connection:** in Live Boat Data for Expedition; in Stations or Live Weather for station updates.

# v0.7.7 quick guide
- **Ribbon:** hold the pointer over an icon for its name. The turning ring means data are loading; you can keep working.
- **Forecasts:** choose files or **Scan now**. Protected `.gre` files are skipped.
- **Met Office UKV:** in Forecasts, choose the hours ahead and select **Download latest**. Tick the extra box for gust, pressure and temperature; the download is larger.
- **Now:** moves the map to the forecast time nearest the present.
- **Expedition format:** in Live Boat Data, choose whether Expedition sends directions as true or magnetic. Check by comparing with its own display. Only the "true" option is scored.
- **Live Boat Data:** shows waypoint readings when they are received. Ground wind marked "derived, unvalidated" is for comparison only and is not scored.
- **Weather analysis only. Not for navigation.**

# v0.7.0 quick guide
1. Start Nightjar: the map, valid-time control and compact toolbar are the default workspace.
2. Open **Forecasts**, check **Map** beside any models/runs to display together, and use **Map groups** to hide forecast categories.
3. Open **Forecast Layers** and independently check variables plus Heatmap, Contour, Arrows and/or Barbs. Read quantitative ranges from the map legends.
4. Open **Basemap** separately for external KAP/image settings.
5. Click a clear map point for **Fixed Point Forecast**; wind speed and true direction are separate. Drag the comparison chart Y-axis to rescale; choose **Auto scale** to reset.
6. Use **Live Weather → Refresh** for observations.
7. Use **Log Replay** for copied logs and **Expedition Sources** for live read-only input. The top Expedition indicator reflects actual message freshness, not just connection state.

# Historical v0.6.2 quick guide

## Map-first workspace
Nightjar opens with the map filling the workspace. Use **Forecasts**, **Stations**, **Live data**, **Analysis** or **Scoring matrix** in the top bar to open only the window you need. Use the **•••** menu for Expedition inputs and the fixed-point meteogram. Drag a window by its title bar, resize it from its lower-right edge, and close it with **×**. The map continues underneath.

The **GRIB overlays** panel is docked at the upper-right edge of the map. Select **+** to expand it and **−** to minimise it. The forecast valid-time controls remain along the bottom map edge.

## Analysis windows
The live weather A–Z table is a separate hideable window. Selecting a live-data row or map station opens the analysis window. Wind speed and true wind direction are separate stacked plots. Clicking an unoccupied map point opens the fixed-point meteogram in its own window. The former speed-error distribution plot is not part of v0.6.2.

## Live Expedition
Open **••• → Expedition inputs**, then expand **Expedition 12.11.17**. Choose **TCP stream** and enter the host/port configured for Expedition's text output, or choose **Read-only log tail** and select the active sparse CSV log. Select **Apply live source**. `Connected` and a changing latest timestamp confirm receipt. Choose **Off** before changing Expedition's output setup.

Nightjar receives only. It does not send NMEA, change Expedition settings or write to its log.

## Rankings
Select a station row or `Nightjar (live Expedition)`, choose 3/6/12/24 hours, then select **Scoring matrix** in the top bar or analysis display selector. Set the MAE and MAAE limits: an error of zero scores 100; an error at or above the selected limit scores 0. The overall agreement score is the mean of speed and direction scores. Only timestamps shared by every eligible model are used; check **Common n** before interpreting a rank.

## UKV
Standard UKV GRIB2 can be scanned normally and appears as `UKV`. Expedition files beginning `grbenc01` are encrypted containers, even if renamed `.txt`; export/save the forecast as standard GRIB2 beside the original and scan that file. Nightjar never modifies the source file.

# User guide

## Forecasts

Use drag-and-drop for individual files, including files with a `.txt` suffix whose binary header is standard GRIB2. For a folder, type its Windows path and select **Scan**. The app shows model, run time, valid range, parameter summary and decoded-field count. A warning means the affected field remains in the inventory but is unavailable for comparison.

“Latest” currently means the greatest GRIB reference time for a named model. Files are not deleted or disabled automatically in this milestone.

## Observations

**Refresh** requests the previous 48 hours for Marine Institute stations M2, M3 and M5. Records are cached by provider, station and UTC timestamp. If a request fails, the UI says the feed is unavailable and continues to use existing cache. Station cards always show observation age.

## Map and chart

The bundled map is intentionally simple and works without internet. Dashed rectangles are GRIB extents. Orange markers are station positions. Select a marker or card to compare station wind speed with U/V-derived model wind at the nearest grid point and nearest loaded forecast valid time.

The chart remains exploratory: it does not interpolate between grid points/times or claim routing skill. The approved scoring matrix ranks only exact matched observation timestamps shared by every eligible model, using the selected MAE and MAAE limits. Treat the rank as location- and window-specific forecast agreement, not a general model verdict.

## Shutdown and recovery

Use **Stop app**. Data already committed to SQLite and imported copies remain available after restart. Closing the browser page attempts the same stop request, and reloading it does not stop the app; an abrupt browser or Windows termination may not deliver it, so use Stop app when possible.

## Troubleshooting

- **Not a standard GRIB2 file:** the file lacks a GRIB edition 2 header. The supplied encrypted UKV file is expected to show this and is deferred.
- **No overlapping records:** the forecast valid period and cached observation window do not overlap. Use samples/observations from the same date or a longer view.
- **Feed unavailable:** retain the cache and retry when Starlink/internet is available.
- **Port already in use:** stop the previous process or run `python -m nightjar_weather --port 8766`.
- **Diagnostic:** select Save diagnostic; the JSON contains app status and errors, but removes exact imported-file paths.

## Observation refresh diagnostics (0.1.1)

The app requests M2, M3 and M5 separately. If one station fails, the other stations can still refresh and the status reads **Partially refreshed · cache active**. If all three fail, it reads **Feed unavailable · cache active**. Neither case removes older cached readings.

After a failed or partial refresh, **Save diagnostic** records each station's HTTP status and query URL. When the provider supplies an error body, only a whitespace-normalised excerpt of at most 512 characters is retained. This is intended to diagnose rejected ERDDAP queries without allowing an unbounded upstream response into the report.

## Interactive forecast map and valid time (0.1.2)

1. Select a forecast card in **Loaded GRIB2**, or select its coverage rectangle on the map. The selected card gains an accent border and its map coverage becomes a solid highlighted outline; other forecast coverages remain visible as dashed outlines.
2. Use the mouse wheel or **+ / −** to zoom. Drag the map to pan. **Reset** returns to the English Channel/Irish Sea overview. **Fit selected** frames the selected GRIB coverage.
3. Use **‹ / ›**, **Play**, or the slider to choose one of the file's decoded valid times. The timestamp shown above the slider is the GRIB valid time displayed in browser-local time.
4. AROME and ICON-D2 times with matching U/V fields display sampled wind vectors. The range label is in knots. Copernicus NWS, and any selected time without a matching wind pair, displays a decoded scalar field as coloured points with the parameter's native units.

The displayed layer is made from decoded values at the selected valid time. Changing time no longer moves or redraws only the coverage outline. Spatial sub-sampling limits the browser payload to 900 finite points while preserving the underlying file and decoded fields in memory. Forecast controls, coastline, imported files, buoy markers and cached observations remain usable without internet; only an explicit observation **Refresh** needs network access.


## Managing observation stations in v0.2.0
The right-hand **Stations & providers** list shows each source, station, position, available variables, last cached observation, age and one of: current, stale, missing, suspect, failed or disabled. A reason appears whenever a station is excluded.

Use the checkbox to enable or disable a station. Disabling stops future refresh and excludes the station from comparison/map selection; it does not delete history. Re-enable it to resume refresh. The **Latest observation summary** retains the most recent cached wind, gust, pressure, air temperature, wave height and wave period where present.

**Refresh** checks every enabled station independently. A partial result is usable. If all enabled requests fail, the application says the feed is unavailable and continues with cache. Refresh interval changes apply to the next cycle while the app remains open.

New Channel-area sources are NOAA NDBC public realtime files for UK Met Office 62103 Channel Lightship and 62107 Sevenstones Lightship. These supplement, not replace, Marine Institute M2/M3/M5. NDBC wind/gust are shown in knots after conversion; waves are metres/seconds.

## Basemap in v0.2.0
The visible map remains the bundled Natural Earth offline map. Official OpenSeaMap offline downloads were prioritised, but no exact current package could be verified for complete Solent/Channel/Irish Sea coverage and safely aligned in this build. No public tiles were bulk-downloaded. Nightjar is for weather analysis, not navigation. Continue to use proper charts and Expedition for navigation.

## Forecast wind/gust limitation
The valid-time display does not yet provide independent mean-wind and gust overlay switches. Those controls are planned for Stage 4 / v0.4.0 so both fields remain tied to the same selected time.


## Stage 4A additions in v0.4.0

### Solent-area METAR stations
The station panel now includes **Southampton Airport (EGHI)** and **Bournemouth Airport (EGHH)** from the NOAA Aviation Weather Center METAR API. These are exposed airport/land observations for Solent-area context, not open-water substitutes. Refresh, enable/disable, cache, freshness and partial-failure behaviour are the same as the existing providers.

### KAP basemap
Open **External basemap**, select the main `ref files\basemap` folder, then **Scan folder**. Choose a `.kap` chart and enable it. KAP bounds and Mercator calibration are read automatically, so the manual bounds boxes are disabled. The first selection creates a browser-ready PNG in local app state; the source chart remains untouched outside Git. Switch the option off to return to Natural Earth. Always retain the visible attribution and use this view for weather analysis only, not navigation.

### New GRIB2 files
Set the forecast folder to the main external `ref files` folder and scan it. The ARPEGE, ECMWF, ICON-EU and MFWAM-AROME files can be selected and played through their valid times. MFWAM is a wave product, so it renders scalar wave layers and is not wind-comparison evidence. Independent mean-wind and gust overlay switches are a Stage 4B feature and are not present in v0.4.0.

### If the GRIB folder has moved
Nightjar remembers the last folder successfully scanned with **Scan now**, but it does not enumerate that folder at startup or on a timer. If the saved folder no longer exists, Nightjar still opens the browser UI and retains imported files, cached observations and settings. Enter the replacement folder's full Windows path and choose **Scan now**. Each later rescan is also an explicit user action.

## v0.4.1 forecast inventory
- A folder rescan fingerprints every GRIB candidate. `unchanged`, `loaded`, `replaced` and `replacement_failed` are shown per file. A failed same-name replacement keeps the preceding usable copy and labels it; it is not presented as the failed replacement.
- Forecasts are grouped by persisted import batch. **Imported at** is Nightjar ingestion time, not an inferred download time. **Run** is the model reference time in UTC; **Valid** is the forecast valid interval in UTC.
- Clear a file or batch checkbox to exclude it from map and comparison without deleting it. The control and batch survive restart; re-check to restore.

## Select all external charts
1. Open **External basemap**, enter the external KAP root and choose **Scan folder**.
2. Pan/zoom the map to the required analysis area, tick **Select all charts intersecting the analysis area**, enable the basemap and choose **Apply and crop to view**.
3. Nightjar indexes embedded KAP calibration, keeps intersecting tiles and chooses the nearest available scale as zoom changes. The map crops each tile at the viewport. Open **Tile diagnostics** for skipped files/reasons.
4. Originals remain in the chosen folder. Browser PNG derivatives are under local app state. Attribution, **weather analysis only - not for navigation**, and Natural Earth fallback always apply.

## Stations and cached status
- The v0.4.1 catalogue has 13 stations. The original seven remain enabled by default. Added: Cork, Guernsey, Jersey and St Mary's airports, Valentia Observatory and Roches Point.
- Status meanings: **live** is inside the source threshold; **stale** is a retained older reading; **no recent data** means no cache; **disabled** stops collection but retains history; **feed error** means the latest request failed and any cache remains visible. Quality is separate; Met Éireann rows are labelled not quality controlled.
- Group by region, provider or type; search and filter by freshness, type and variables. This view persists locally and does not enable/disable collection. Use each station checkbox for collection changes.
- Bramblemet, Chimet and related Solent sites are not silently scraped. Their status is awaiting permission until a supported machine feed and local-caching right are confirmed.

## Direction comparison
- Speed remains the plotted quantity. Point tooltips and the evidence table add true-north meteorological wind-from direction at the same station and matched UTC time.
- Signed circular direction error is forecast minus observed wrapped to `-180°..+180°`; MAAE is the mean absolute angular error. `359°` and `1°` are two degrees apart.
- Calm (<=0.5 kn), variable and missing direction are counted and excluded only from direction statistics; a valid speed match remains. No model score or ranking is calculated.


## v0.4.2 startup and forecast analysis

The dashboard opens before retained data and the KAP library are processed. The top task pill shows the operation, current filename and count. The remembered external GRIB folder is not scanned automatically. Select **Scan now** when you want to enumerate it; unchanged files reuse the local decode cache and a changed same-name file receives a new identity.

Use the overlay checkboxes to combine mean wind, gust, pressure, temperature, supported waves and currents at the timestamp shown by the main slider. Missing gust is shown as unavailable and does not move the slider. Choose arrows or barbs and contour display. Hover the map for nearest grid values; click an empty point to pin and open its meteogram.

Use **Map preset** for nine analysis areas. **Compare latest run per model only** filters comparisons without deleting history. Individual file and batch toggles still persist. Day/night, nautical/metric units and UTC/UK/computer-local display time are saved. The left menu button collapses the entire forecast pane. Station selection is separate from the A–Z live table beside/below the plot.

Runs with no usable matches are absent from the chart legend and evidence table but remain in inventory. The evidence note distinguishes outside-grid from no usable matches. All maps remain weather-analysis aids only and must not be used for navigation. External KAP files remain in the remembered folder; Natural Earth is the offline fallback.

## v0.5.0 copied boat-log replay
1. Work from a copy of Expedition `logfile.csv`; do not select a live/active Expedition file.
2. In the left pane, open **Copied boat-log replay**, enter the copied file path and select a UTC start.
3. Choose **Index / restore replay**. A cold index can take several seconds; an unchanged SHA-256 index is reused on later launches.
4. Use the replay slider or play button. The amber track and current point appear on the map.
5. The replay readout shows ground wind only when a complete logged vector case exists. It names the derivation method. If inputs are incomplete, it names the missing fields instead of estimating them.

Nightjar persists the source path, source fingerprint and selected UTC start under local application state. It stores parsed derivatives in `replay.db`; it does not modify the source CSV or connect to Expedition, NavLink or instruments.

### Ground-relative wind assumptions
- Preferred case: `AWS` + signed `AWA` + true `HDG` + GPS `SOG`/`COG`. AWS/SOG are knots; AWA is assumed signed from the bow with starboard positive; HDG/COG are assumed true-north degrees.
- Alternate case: `TWS`/`TWD` + current `Set`/`Drift`. TWS/drift are knots; TWD is true-north wind-from; set is the direction towards which current flows.
- If those conventions are not valid for a particular Expedition export, do not use the derived value until the logged conventions are confirmed.

## v0.5.0 GRIB and map controls
- The forecast inventory is split into **Wind GRIBs**, **Current / tide / wave GRIBs**, and **Other GRIBs**. Within each section, model groups are alphabetical and rows are newest imported first. Model colour is consistent within the current page.
- Compact rows show only inclusion, GRIB name, model run time and the first error/warning. Select a row for map controls.
- The selected GRIB's menu lists each supported variable. Unavailable variables are greyed out. Select the variable, then its style (arrows, barbs, heatmap or contour where applicable). A missing variable never moves the selected valid time.
- Station, replay, basemap and refresh controls now share the left pane. **Hide menu pane** hides only this pane; the map and comparison remain.
- A live (not stale/cached) station with wind speed and direction draws a wind glyph on the map.

## v0.5.0 station analysis
The speed plot is followed by:
- **True wind direction (circular):** each series is unwrapped across north so 359° to 1° is a 2° change rather than a 358° jump. Axis labels remain modulo 360°.
- **Speed error distribution:** a signed forecast-minus-observed histogram. Negative is forecast low; positive is forecast high.

Hover **MAE** for “Mean Absolute Error”, the average absolute speed error. Hover **MAAE** for “Mean Absolute Angular Error”, the average shortest 0–180° circular direction difference.

Scores and ranking remain disabled. The current feedback is not approval of the proposed formula; representative fresh GRIBs, common matched samples, evidence minimums and G2 approval are still required.

## Basemap diagnostics in v0.5.0
**Tile diagnostics** now separates full calibrated count, unchanged metadata reused, changed charts reindexed, intersecting charts, skipped charts and sampled analysis-area gaps. A viewport request also reports the selected tile names/bounds, scale, visible-at-scale count and whether a safety cap truncated selection. Use those actual viewport values before classifying an east-of-Isle-of-Wight blank as source coverage, indexing, selection or drawing.

## v0.5.1 manual scan, replay and layout

### GRIB directory
Enter the folder path and select **Scan now**. Nothing watches or rescans that directory automatically. A scan can be slow because Nightjar enumerates entries, reads each candidate header, hashes every complete GRIB (up to four files at once for I/O), then restores a cache or decodes/backs up changed content serially. OneDrive hydration, antivirus and cold disks may add delay. The version number alone does not force a reload; if an unexpected cold load occurs, save a diagnostic after the scan.

### Replay
Only the track up to the current replay time is visible. The black shaft of each one-minute barb extends toward the direction the ground-relative wind comes from. Choose 1×, 10×, 60×, 300× or 900×; playback advances against logged UTC rather than one arbitrary row per tick. Enter a UTC timestamp and select **Jump**. Hover near the elapsed track for UTC, SOG/COG, heading, true/apparent wind, set/drift and derived ground-wind values when logged.

### Layout and maps
**Hide Menu** removes only the left pane and leaves the full map/comparison column. The speed chart and live table share the first region; true wind direction, histogram and evidence/Latest delta each follow in their own document-flow region. External basemap and Supported in this build are at the pane bottom. Viewport tile selection may combine neighbouring chart scales to fill coverage; diagnostics distinguish all intersecting charts, nearest-scale charts, selected charts and sampled gaps.
