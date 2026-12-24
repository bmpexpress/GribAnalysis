# v0.7.8 known issues

Updated 23 December 2026 after the laptop test of v0.7.8. All 13 checks that were run passed. Nothing in the next two sections has been implemented yet.

## Problems found in the test
- **Charts load slowly and look blurry:** until a sharp tile arrives, the map shows an enlarged low-detail copy, or nothing. Charts are cut into tiles one at a time, and the page asks for the low-detail copy of every chart in view (up to 24) before any sharp tile. A detailed 4096 x 4096 test chart took 2.7 seconds in a Linux container, so 24 could take over a minute on first use. Proposed fix: load sharp tiles nearest the centre first, prepare charts in the background after a folder is chosen, use more than one processor core, show progress, and choose a sharper tile size. Tiles that fail are not retried at present; add a retry.
- **Live Boat Data buttons are untidy:** the buttons and the message count run together. Put the connection buttons on one row, the status on its own line and the raw data buttons on another row.

## Requested changes
- **UKV download area:** download only the area shown in the current map view, as decided by the owner, and say so beside the download button. A UKV forecast then has no values outside that view, so stations and boat positions outside it are not compared; the note must say this too. Each hourly file is now downloaded whole: about 51 MB for 24 hours of wind. A test on 24 December read only the blocks needed from one wind speed file and gave identical values: 278 KB for the Solent and 474 KB for the Channel, instead of 1,130 KB.
- **Boat track:** draw a line on the map showing the track received from Expedition.
- **Boat track scoring:** score the track against the wind models with the same matrix as the weather stations. The comparison already uses the boat's position at each reading when the boat is selected on the map, up to 48 hours back. Make this easy to find, and show it beside the overall station agreement without mixing the two.

## Also planned for v0.7.9
- **Reloading the page stops the app:** wait a few seconds before stopping, and carry on if the page comes back. Closing the page still stops the app.
- **GRIB2 packing template 5.2:** close to template 5.3, which is already supported.
- **TCP and log input, waypoint messages and long sessions:** add automated tests with simulated data. A check with real Expedition data is still needed.

## Memory measurements
Measured in a Linux container with 12 test charts of 4096 x 4096 pixels, not on the Surface:
- v0.7.7: Chrome used about 660 MB with charts and about 200 MB without.
- v0.7.8: about 220 to 280 MB on a normal display, and 462 MB on a high-resolution display after moving over many areas, when the chart limit was reached.

## Needs evidence or access that is not available yet
- **Expedition gust channels:** the manual defines TWG (gust speed) and TWDG (gust direction), but the capture of 23 December held no recognisable gust value, so their channel numbers are unknown. Nightjar shows its own calculated gust until a capture contains them.
- **Expedition format, true or magnetic:** messages do not say which reference their directions use. Compare heading with Expedition's own display, then choose the matching option. Only the "true" option is scored.
- **PGN 126720 (Garmin/Expedition specific):** stays undecoded until the manufacturer, sub-protocol and field mapping are verified from captures. Low priority now that the Expedition format works.
- **Windycator (Ian Millard) stations:** on 23 December 2026 windycator.com showed only a "Launching Soon" page with no station data. When it opens, its owner's permission is needed first.
- **Other buoys:** Gascogne (62001) has no current NDBC data file. Cefas WaveNet carries waves rather than wind, with licences that vary by record. No open wind feed was found for L3, L4 or Trinity House beyond the lightships already included.
- **Stations used by Expedition, SailFlow and Squid X:** the three source lists were not available for review. SailFlow stations are not added without a data agreement.

## Checks still to do on the laptop or on board
- Confirmed on the laptop: ground wind, calculated gust, boat symbol, both stop buttons, tooltip, Fixed Point Forecast, forecast removal and overall agreement. Chrome used less than 2 GB, against 3,004 MB with v0.7.7. A session of over an hour, with more than 30,000 messages, was stable.
- Not yet confirmed: a session of several hours, TCP and log input, and waypoint messages (PGN 129284 and 129301).

## Limits
- Protected `.gre` files are ignored. Use the Met Office UKV download or a standard GRIB2 export instead.
- GRIB2 packing templates 5.2 and 5.42, and GRIB1, are not supported; each affected field gives its reason.
- Without NumPy the app still works, but decoding is much slower. The UKV download needs both NumPy and h5py.
- Scores measure model agreement at one location and time window; they do not guarantee routing skill.
- Heatmaps and contours interpolate between forecast points and add no forecast resolution.
- Boat readings stored by v0.7.7 and earlier are wind over the water. They are kept but not compared.
- Only KAP charts are cut into tiles. A PNG, JPEG or WebP map is still loaded whole.
- The first view of each chart is slower while its tiles are made. They are then kept in the app's cache.
- Closing or reloading the page also stops the app, as in earlier versions. Start it again with `run.cmd`.
