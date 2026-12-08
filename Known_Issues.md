# v0.7.0 known issues and external validation gates

- **Live Connection** Should be UDP instead of TCP as the connection Type. Boxes to fill in the host IP address and Port number keep closing when trying to fill them in. Leave them open. Currently refuses to connect saying target machine refuses connection. Error code is: "reconnecting: [WinError 10061] No connection could be made because the target machine actively refused it"
- **Log Tail Connection** Should point the programme at folder containing the logs. Programme should then identify the latest log file and read from that. Give user option to add other log files for it to read from for comparison. 
- **Compare Log** Add feature to compare boat log to predictions, similar to weather stations, but uses boat previous log locations and data to get the predicted weather and calculate rankings.
- **Encrypted Expedition UKV:** the supplied `grbenc01` container is not a standard GRIB message and has no published decoder. A standard UKV GRIB2 export is required.
- **Sentence/field coverage:** NMEA MWD/MWV, RMC/GGA, HDT/VHW, JSON/key-value input and known sparse CSV fields are supported. Proprietary fields not observed during testing remain unverified.
- **Onboard validation pending:** real TCP/log acquisition, field mapping, stale-state timing, reconnect behaviour and non-interference require the planned laptop/onboard check.

