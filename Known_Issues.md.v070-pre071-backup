# v0.7.1 known issues and external validation gates

- **Encrypted Expedition UKV:** the supplied `grbenc01` container is not a standard GRIB message and has no published decoder. A standard UKV GRIB2 export is required.
- **Sentence/field coverage:** NMEA MWD/MWV, RMC/GGA, HDT/VHW, JSON/key-value input and known sparse CSV fields are supported. Proprietary fields not observed during testing remain unverified.
- **Onboard validation pending:** real TCP/UDP/log acquisition, field mapping, stale-state timing, reconnect behaviour and non-interference require the planned laptop/onboard check.
- **Scoring scope:** rankings measure model agreement at a selected location/window and do not guarantee routing skill.
- **Display interpolation:** heatmaps and contours are visual interpolation over native decoded values; they do not add forecast resolution.

## v0.7.1 acceptance checks (implementation supplied; hardware/desktop trial pending)
- Verify manual file/folder selection and latest-run filtering on the Windows laptop.
- Verify incoming UDP Expedition data at the configured local port, field mapping and stale/reconnect indication. No Expedition connection trial has been performed.
- Check layer-panel drag/hide/reopen and compact top-bar layout at Windows scaling.
