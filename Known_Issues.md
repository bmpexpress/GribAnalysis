# v0.7.0 known issues and external validation gates

- **Encrypted Expedition UKV:** the supplied `grbenc01` container is not a standard GRIB message and has no published decoder. A standard UKV GRIB2 export is required.
- **Live Expedition TCP port:** Nightjar deliberately does not guess or probe ports. Enter the read-only stream host and the port configured in Expedition 12.11.17.
- **Sentence/field coverage:** NMEA MWD/MWV, RMC/GGA, HDT/VHW, JSON/key-value input and known sparse CSV fields are supported. Proprietary fields not observed during testing remain unverified.
- **Onboard validation pending:** real TCP/log acquisition, field mapping, stale-state timing, reconnect behaviour and non-interference require the planned laptop/onboard check.
- **Scoring scope:** rankings measure model agreement at a selected location/window and do not guarantee routing skill.
- **Display interpolation:** heatmaps and contours are visual interpolation over native decoded values; they do not add forecast resolution.

Resolved v0.6.2 interface feedback is recorded in `CHANGELOG.md` and the v0.7.0 verification record rather than retained as open issues.
