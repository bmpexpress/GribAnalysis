# v0.7.8 known issues

Updated 23 December 2026. All problems and requests from the v0.7.7 review are implemented; see `CHANGELOG.md`. No open faults are known.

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
- Chrome memory with the real charts. It was 3,004 MB with v0.7.7.
- Ground wind against Expedition's own GWD and GWS display, and the boat symbol against its heading.
- Memory growth and effect on Expedition over a session of several hours.
- TCP and log input, and waypoint messages (PGN 129284 and 129301).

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
