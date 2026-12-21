# v0.7.3 known issues and external validation gates
- **Encrypted Expedition UKV:** the supplied *.gre files have decoder libraries available in Python. Use these to implement decoding of the UKV files.
- **Sentence/field coverage:** NMEA MWD/MWV, RMC/GGA, HDT/VHW, JSON/key-value input and known sparse CSV fields are supported. Proprietary fields not observed during testing remain unverified.
- **Onboard validation pending:** real TCP/UDP/log acquisition, field mapping, stale-state timing, reconnect behaviour and non-interference require the planned laptop/onboard check.
- **Scoring scope:** rankings measure model agreement at a selected location/window and do not guarantee routing skill.
- **Display interpolation:** heatmaps and contours are visual interpolation over native decoded values; they do not add forecast resolution.
- ** Grib decoding is very slow ** Improve grib loading speed.
- ** Graphics updates are very slow** Improve graphic update speed.
- ** Skim data from Ian Millard Windycator Website** Implement data skimming from Windycator website to provide additional weather station data. 
- ** NMEA 2000 ** Data from expedition is in NMEA2000 "Digital Yacht" Format or "Expedition" data format. Add these as options to the incoming data stream and make them selectable.

## v0.7.4 diagnostic follow-up
- Validate actual Expedition UDP payload format against selected parser and check complete wind/position observations using the new raw viewer.

### v0.7.5 position validation gates
- Verify whether Expedition emits PGN 129029 as a complete Base64 payload or as separate NMEA 2000 fast-packet CAN frames; fragmented frames are not yet reassembled.
- AIS PGNs describe AIS targets and must not be used as own-vessel position without independently verified own MMSI/source identity.
- Validate actual 129025/129029 position, true wind PGN 130306, freshness and stored observations onboard.

### v0.7.6 unresolved integration
- Decode Garmin/Expedition-specific PGN 126720 only after manufacturer/subprotocol and field mapping are verified from captures.
- Add water-relative-to-ground wind vector conversion once heading, true-north set/drift and reference semantics are validated.
- Extend complete PGN 129284 and 129301 navigation data parsing with separate waypoint and vessel-position fields; never substitute waypoint coordinates for boat position.
