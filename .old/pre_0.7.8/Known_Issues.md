# v0.7.7 known issues

Updated 23 December 2026 after the first laptop review of v0.7.7. Nothing in the first two sections has been implemented yet.

## Problems found in the review
- **Scored boat wind is relative to the water:** with the Expedition format the app stores TWD/TWS, which are water wind, while forecasts are ground wind. Read GWD (channel 94) and GWS (channel 95) and score those instead. Boat observations stored so far need to be marked or excluded.
- **Derived ground wind differs from Expedition's:** accepted by the owner, because the boat's wind data are water wind. In the capture of 23 December, water wind plus current gave 13.58 kn from 202.0° and Expedition sent 13.56 kn from 201.9°. The app's apparent-wind method gave 14.2 kn from 198.7°. Show GWD/GWS when received, and otherwise prefer water wind plus current.
- **No gust values from Expedition:** Expedition's channels are TWG (gust speed) and TWDG (gust direction). Its manual of October 2026 defines them but describes no calculation, period or setting to enable them. With them ticked in the Exp Tx filter, the capture of 23 December held no value recognisable as a gust, so their channel numbers are unknown. Proposed: calculate the highest GWS of the last 10 minutes in the app, with the direction at that moment, labelled as calculated.
- **High memory use:** see "Memory and processor review" below.
- **Fixed Point Forecast is wrong or incomplete:**
  - It shows only the forecast selected last, so selecting a current forecast hides the wind models. It should show every mapped model, labelled.
  - The direction panel handles wind only. Current direction should be shown for current forecasts.
  - The speed axis never goes below 5.8 and its steps are not round numbers.
  - Lines join widely spaced forecast times, which distorts tidal currents when a file changes to longer steps. Mark the actual forecast times.
- **Tooltip does not say which model a value comes from:** add the model name and its colour to each line.

## Requested changes
- Draw the boat as a small plan-view hull with the bow pointing along the heading. Without a true heading, use COG and show the difference.
- Add a **Stop connection** button for the Expedition input and another for live station updates.
- Add a button to remove a GRIB from the list. It must never delete the original file.
- Change the default MAAE zero-score limit from 45° to 20°.
- Scoring matrix: add an overall agreement value for each GRIB over the period, as the mean over all weather stations common to the compared GRIBs.

## Memory and processor review
Measured in a Linux container with the three sample GRIBs, not on the Surface:
- The Python server used 43 MB after a restart and 123 MB with two models playing. It used about 1.3 processor cores while decoding and almost none when idle.
- On the laptop Chrome used 3,004 MB with Nightjar as its only open tab.
- The page used about 7 MB for its own data. Chrome used about 200 MB in total without charts.
- With 12 test charts of 4096 x 4096 pixels, Chrome rose to about 660 MB. The app sends each chart as one full-size image and allows up to 24 at once.
- Proposed fix: send charts as small tiles at the resolution on screen, keep a limited number in memory, and keep loaded tiles when the map moves.

## Needs evidence or access that is not available yet
- **Expedition format, true or magnetic:** messages do not say which reference their directions use. Compare heading with Expedition's own display, then choose the matching option. Only the "true" option is scored.
- **PGN 126720 (Garmin/Expedition specific):** stays undecoded until the manufacturer, sub-protocol and field mapping are verified from captures. Low priority now that the Expedition format works.
- **Windycator (Ian Millard) stations:** on 23 December 2026 windycator.com showed only a "Launching Soon" page with no station data. When it opens, its owner's permission is needed first.
- **Other buoys:** Gascogne (62001) has no current NDBC data file. Cefas WaveNet carries waves rather than wind, with licences that vary by record. No open wind feed was found for L3, L4 or Trinity House beyond the lightships already included.
- **Stations used by Expedition, SailFlow and Squid X:** the three source lists were not available for review. SailFlow stations are not added without a data agreement.

## Checks still to do on the laptop or on board
- Confirmed on the laptop: Expedition format over UDP receives and stores data, current rate and set appear, forecasts load quickly, the new stations load, the UKV download works and the map displays correctly.
- The owner reports the memory, raw data, heading, wind value and reconnection checks as acceptable.
- Not yet confirmed: memory growth and effect on Expedition over a long session, TCP and log input, and waypoint messages (PGN 129284 and 129301).

## Limits
- Protected `.gre` files are ignored. Use the Met Office UKV download or a standard GRIB2 export instead.
- GRIB2 packing templates 5.2 and 5.42, and GRIB1, are not supported; each affected field gives its reason.
- Without NumPy the app still works, but decoding is much slower. The UKV download needs both NumPy and h5py.
- Scores measure model agreement at one location and time window; they do not guarantee routing skill.
- Heatmaps and contours interpolate between forecast points and add no forecast resolution.
