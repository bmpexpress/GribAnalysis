# v0.7.9 known issues

Updated 24 December 2026. The eight items agreed after the v0.7.8 laptop test are implemented and tested in a Linux container with simulated data. They have not been checked on the laptop yet.

## Measurements
Measured in a Linux container, not on the Surface:
- **Chart loading:** with 12 simple test charts and an empty cache, all charts in view were ready in 3.2 seconds, against 5.6 seconds with v0.7.8. Eight more detailed 4096 x 4096 charts were prepared in 5.4 seconds, the first in 1.6 seconds.
- **UKV download:** four hourly steps with all quantities took 7.6 MB for the Solent, 10.3 MB for the Channel and 18.9 MB for the whole area. Sampled wind speeds were identical.
- **Chrome memory:** 505 MB on a high-resolution display after moving over many areas, when the chart limit was reached. v0.7.8 used 462 MB in the same test. The increase comes from the higher limit, which keeps charts sharper.

## Needs evidence or access that is not available yet
- **Expedition gust channels:** the manual defines TWG (gust speed) and TWDG (gust direction), but the capture of 23 December held no recognisable gust value, so their channel numbers are unknown. Nightjar shows its own calculated gust until a capture contains them.
- **Expedition format, true or magnetic:** messages do not say which reference their directions use. Compare heading with Expedition's own display, then choose the matching option. Only the "true" option is scored.
- **PGN 126720 (Garmin/Expedition specific):** stays undecoded until the manufacturer, sub-protocol and field mapping are verified from captures. Low priority now that the Expedition format works.
- **Windycator (Ian Millard) stations:** on 23 December 2026 windycator.com showed only a "Launching Soon" page with no station data. When it opens, its owner's permission is needed first.
- **Other buoys:** Gascogne (62001) has no current NDBC data file. Cefas WaveNet carries waves rather than wind, with licences that vary by record. No open wind feed was found for L3, L4 or Trinity House beyond the lightships already included.
- **Stations used by Expedition, SailFlow and Squid X:** the three source lists were not available for review. SailFlow stations are not added without a data agreement.

## Checks still to do on the laptop or on board
- Confirmed on the laptop with v0.7.8: ground wind, calculated gust, boat symbol, both stop buttons, tooltip, Fixed Point Forecast, forecast removal and overall agreement. Chrome used less than 2 GB, against 3,004 MB with v0.7.7. A session of over an hour, with more than 30,000 messages, was stable.
- Not yet confirmed with real data: a session of several hours, TCP and log input, and waypoint messages (PGN 129284 and 129301). Automated tests now cover all three with simulated data.
- New in v0.7.9: chart speed and sharpness with the real chart folder, the boat track and its score, the UKV area and page reload. See `docs/TEST_PLAN.md`.

## Limits
- Protected `.gre` files are ignored. Use the Met Office UKV download or a standard GRIB2 export instead.
- GRIB2 packing template 5.42 and GRIB1 are not supported; each affected field gives its reason.
- Without NumPy the app still works, but decoding is much slower. The UKV download needs both NumPy and h5py.
- Scores measure model agreement at one location and time window; they do not guarantee routing skill.
- Heatmaps and contours interpolate between forecast points and add no forecast resolution.
- Boat readings stored by v0.7.7 and earlier are wind over the water. They are kept but not compared.
- Only KAP charts are cut into tiles. A PNG, JPEG or WebP map is still loaded whole.
- The first view of a chart takes longer if its tiles are not ready yet. They are then kept in the app's cache.
- A UKV forecast has no values outside the map view used for its download.
- UKV size estimates are approximate.
- Closing the last page stops the app after about eight seconds. Chrome slows pages that have been hidden for several minutes, so a hidden second page may not keep the app running when the other is closed. Start it again with `run.cmd`.
