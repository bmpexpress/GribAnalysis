# v0.7.7 known issues

## Needs evidence or access that is not available yet
- **Expedition format, true or magnetic:** Expedition's messages do not say which reference their directions use. Compare heading or TWD with Expedition's own display, then choose the matching option. Only the "true" option is scored.
- **PGN 126720 (Garmin/Expedition specific):** stays undecoded until the manufacturer, sub-protocol and field mapping are verified from captures.
- **Derived ground wind:** shown in Live Boat Data for comparison only. It is not stored or scored until heading, set/drift and wind reference have been validated on board.
- **Windycator (Ian Millard) stations:** on 23 December 2026 windycator.com showed only a "Launching Soon" page with no station data, so there is nothing to collect. When it opens, its owner's permission is needed first.
- **Other buoys:** Gascogne (62001) has no current NDBC data file. Cefas WaveNet carries waves rather than wind, with licences that vary by record. No open wind feed was found for L3, L4 or Trinity House beyond the lightships already included.
- **Stations used by Expedition, SailFlow and Squid X:** the three source lists were not available for review. SailFlow stations are not added without a data agreement.

## Onboard and target-laptop checks still to do
- Real TCP/UDP/log acquisition, field mapping, stale-state timing, reconnect and non-interference with Expedition.
- Waypoint messages (PGN 129284 and 129301) are tested with constructed messages only.
- Decode speed and memory use have been measured in a Linux container, not on the Surface.

## Limits
- Protected `.gre` files are ignored. Use the Met Office UKV download or a standard GRIB2 export instead.
- GRIB2 packing templates 5.2 and 5.42, and GRIB1, are not supported; each affected field gives its reason.
- Without NumPy the app still works, but decoding is much slower. The UKV download needs both NumPy and h5py.
- Scores measure model agreement at one location and time window; they do not guarantee routing skill.
- Heatmaps and contours interpolate between forecast points and add no forecast resolution.
