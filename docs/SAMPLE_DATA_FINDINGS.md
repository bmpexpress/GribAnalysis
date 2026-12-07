# v0.6.1 UKV sample finding

`EX_UM_UKV_0018_26Sep26_233856.gre.txt` is 43,712 bytes, starts with ASCII `grbenc01`, contains no `GRIB` marker and has near-uniform high-entropy payload bytes. It is therefore not a normal GRIB1/GRIB2 stream and cannot be passed to the existing decoder. v0.6.1 recognises this exact container class and requests a standard GRIB2 export. No claim is made that the encrypted payload was decoded.

# Supplied sample findings

Checked on 30 November 2026. Source files remain outside Git.

| Sample | Result |
|---|---|
| `EX_Arome_001_26Sep26_233856.grb.txt` | Standard GRIB2; centre 85; run 26/09/2026 15:00 UTC; regular 85×32 grid; 89/89 fields decoded; extent approximately 50.58–50.89°N, 1.66–0.82°W. |
| `EX_ICON_D2_002_26Sep26_233856.grb.txt` | Standard GRIB2; centre 78; run 26/09/2026 21:00 UTC; regular 43×17 grid; 91/91 fields decoded; extent approximately 50.58–50.90°N, 1.66–0.82°W. |
| `EX_Copernicus_NWS_0028_26Sep26_233856.grb.txt` | Standard GRIB2 ocean discipline; centre 512; run 26/09/2026 00:00 UTC; regular 28×22 grid; 80/80 fields decoded; 1.64–0.82°W, 50.61–50.89°N. |
| `EX_UM_UKV_0018_26Sep26_233856.gre.txt` | Begins `grbenc01`, not a standard GRIB header; correctly rejected. UKV is deferred by owner decision. |
| `logfile.csv` | 44,526,064 bytes; Expedition v12.6.6 sparse CSV; 129,606 data records; first UTC 13/09/2026 06:31:18.5088, last UTC 17/10/2026 14:08:54.2688. Contains timestamp, latitude/longitude, AWA/AWS, TWA/TWS/TWD, HDG, COG/SOG, BSP and other fields. |

The log inspection establishes that records are sparse key/value pairs and not one fixed full row per sample. It does not approve or enable live reading, wind-reference conversion or boat-data scoring.


## Stage 4A external files checked on 2 December 2026

| File | Result |
|---|---|
| `arpege_0_1.2026-12-02T00-00-00Z.grb2` | Standard GRIB2; ARPEGE/centre 84; 719/719 fields decoded; no warnings; 103 map times; extent 12.0°W–3.10°E, 48.4–52.3°N. |
| `ecmwf_0_25.2026-12-01T12-00-00Z.grb2` | Standard GRIB2; ECMWF/centre 98; 384/384 fields decoded; no warnings; 65 map times; extent 12.0°W–3.25°E, 48.5–52.5°N. |
| `icon_eu.2026-12-02T00-00-00Z.grb2` | Standard GRIB2; ICON-EU/centre 78; 650/650 fields decoded; no warnings; 93 map times; extent 12.0°W–3.0625°E, 48.4375–52.3125°N. |
| `mfwam_arome_0_025.2026-12-02T00-00-00Z.grb2` | Standard wave GRIB2; MFWAM-AROME/centre 84; 378/378 fields decoded; no warnings; 42 map times; significant-wave layers render; extent 8.0°W–3.025°E, 48.475–52.275°N. |

External KAP inventory: `OSM-OpenCPN2-KAP-Channel-20240331-1854` contains 713 `.kap` files plus `info.txt`; `OSM-OpenCPN2-KAP-NorthernAtlantic-20240325-2026` contains 782 `.kap` files plus `info.txt`. Actual Solent-covering charts decoded and visually checked: `L10-336-504-16-16_10.kap`, `L12-1368-2032-16-8_12.kap` and `L14-5488-8120-16-16_14.kap`. Source assets remain outside Git.

## v0.4.1 revised external inputs checked 2 December 2026

All located `.grb2` inputs in external `ref files` decoded with the installed pure-Python decoder and no field warnings:

| File | SHA-256 | Product/run UTC | Decoded | Valid UTC | Container time |
|---|---|---|---:|---|---:|
| `arome_0_025.2026-12-02T03-00-00Z.grb2` | `e0becb7455d05fdd3a834fd5f27a0248bdc93881b8bed50e67afd968f4e02c20` | AROME 02 Dec 03Z | 413/413 | 02 Dec 03Z–04 Dec 06Z | 67.305 s |
| `arpege_0_1.2026-12-02T00-00-00Z.grb2` | `76f55ea8bfecc307db1df0b8d0a7557db9ee7a78ab02ac07f5189776874a45b5` | ARPEGE 02 Dec 00Z | 719/719 | 02 Dec 00Z–06 Dec 06Z | 3.818 s |
| `ecmwf_0_25.2026-12-01T12-00-00Z.grb2` | `957b6a2f98b27c700ae1ce0b86c55462de2fed124f158f4173915f3e303c62f4` | ECMWF 01 Dec 12Z | 384/384 | 01 Dec 12Z–11 Dec 12Z | 0.395 s |
| `icon_eu.2026-12-02T00-00-00Z.grb2` | `930462675acd0dcff0844c87bcf217a79bc5b4b33ddacfe1c9ae5c524b20a243` | ICON-EU 02 Dec 00Z | 650/650 | 02 Dec 00Z–07 Dec 00Z | 5.693 s |
| `mfwam_arome_0_025.2026-12-02T00-00-00Z.grb2` | `8292eaf7e4a366763cef96dbe18d45826380c39cefbfa7cde3d7a93dafe69932` | MFWAM-AROME 02 Dec 00Z | 378/378 | 02 Dec 01Z–03 Dec 18Z | 40.667 s |
| `myocean_ibi.2026-12-01T00-00-00Z.grb2` | `6586f2d06ccef2d610c4b5e5a691f73277015a54668daf33c53706c9829af6bb` | Copernicus IBI 01 Dec 00Z | 480/480 | 01 Dec 00Z–10 Dec 23Z | 66.225 s |

The last two model refinements are filename-plus-centre identification corrections: centre 84 `arome_*` is AROME rather than ARPEGE; centre 255 `myocean_ibi*` is Copernicus IBI rather than an anonymous centre. The supplied files do not reproduce a decode/load failure. Same-name change/failure behaviour is covered separately by the replacement regression.


## v0.4.2 labelled fixture findings
Labelled in-repository fixtures cover shared mean-wind times, gust available only at a later time, pressure in Pa, temperature in K, significant waves, and U/V currents. The exact-time gust request at the mean-wind time returns `no_usable_matches` at that same timestamp. Canonical display conversions are hPa, degrees Celsius and knots. These fixtures prove behaviour, not that every owner's GRIB contains every layer; actual file capability remains inventory-driven.

## v0.5.0 full copied-log replay findings
The byte-identical 30 November copies have SHA-256 `9e64c9c2af151c727ef9603feb73f8407cdcabcc705d16452e0a2e6c753fd44e`. The full 44,526,064-byte file contains 129,606 sparse rows, 119,775 usable UTC values, 117,107 positions and 116,695 rows supporting one ground-wind vector method. There are 15 timestamp gaps over 60 seconds; maximum 1,622,818.022 seconds. Cold persistent index took 8.401 seconds and unchanged repeat 0.080 seconds in the container. Source size, mtime and hash were unchanged.
