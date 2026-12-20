# v0.7.1 known issues and external validation gates

- **Encrypted Expedition UKV:** the supplied *.gre files have decoder libraries available in Python. Use these to implement decoding of teh UKV files.
- **Sentence/field coverage:** NMEA MWD/MWV, RMC/GGA, HDT/VHW, JSON/key-value input and known sparse CSV fields are supported. Proprietary fields not observed during testing remain unverified.
- **Onboard validation pending:** real TCP/UDP/log acquisition, field mapping, stale-state timing, reconnect behaviour and non-interference require the planned laptop/onboard check.
- **Scoring scope:** rankings measure model agreement at a selected location/window and do not guarantee routing skill.
- **Display interpolation:** heatmaps and contours are visual interpolation over native decoded values; they do not add forecast resolution.
- ** Grib decoding is very slow ** Improve grib loading speed.
- ** Graphics updates are very slow** Improve graphic update speed.
- ** Basemap only displays in center of screen** Should display full screen size, not just in center. Keep aspect ratio correct.
- ** Skim data from Ian Millard Windycator Website** Implement data skimming from Windycator website to provide additional weather station data. 
- ** NMEA 2000 ** Data from expedition is in NMEA2000 "Digital Yacht" Format or "Expedition" data format. Add these as options to the incoming data stream and make them selectable.
- ** Entering data into options** Does not work as the text entered into option boxes dissappears regularly when trying to enter and is replaced by default value. Change this behavior. 