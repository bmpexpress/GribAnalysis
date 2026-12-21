"""Guarded in-place v0.7.5 update. Run from existing GribAnalysis root.
Default is dry-run; --apply writes with rollback originals under .old.
"""
from pathlib import Path
import argparse
import ast
import re

FILES=['src/nightjar_weather/live_expedition.py','src/nightjar_weather/__init__.py','pyproject.toml','CHANGELOG.md','AI_CONTEXT.md','Known_Issues.md','docs/REQUIREMENTS.md']

def one(t,old,new):
    if t.count(old)!=1: raise ValueError(f'Unexpected baseline: anchor count {t.count(old)} for {old[:90]!r}')
    return t.replace(old,new,1)

def live(t):
    t=one(t,'_N2K_PGNS = {127250, 128267, 129025, 129026, 130306}', '_N2K_PGNS = {127250, 128267, 129025, 129026, 129029, 130306}')
    t=one(t,'    if len(line) > 160:', '    if len(line) > 1024:')
    old='''    if len(parts) != 7 or parts[0] != "!PDGY":
        return None
    _, pgn, priority, source, destination, timer, encoded = parts
    if not all(re.fullmatch(r"[0-9]+", word) for word in (pgn, priority, source, destination)):
        return None
    pgn, priority, source, destination = map(int, (pgn, priority, source, destination))
    if not (pgn in _N2K_PGNS and priority <= 7 and source <= 253 and destination == 255):
        return None
    if not re.fullmatch(r"[0-9]+(?:\\.[0-9]+)?", timer):
        return None'''
    new='''    if parts[0] != "!PDGY":
        return None
    if len(parts) == 4:
        # Expedition UDP: !PDGY,PGN,destination,base64-payload
        _, pgn_text, destination_text, encoded = parts
        if not (pgn_text.isascii() and pgn_text.isdecimal()
                and destination_text.isascii() and destination_text.isdecimal()):
            return None
        pgn, destination = int(pgn_text), int(destination_text)
        if destination != 255 or pgn not in _N2K_PGNS:
            return None
    elif len(parts) == 7:
        # Preserve the existing Digital Yacht seven-field envelope.
        _, pgn_text, priority, source, destination, timer, encoded = parts
        if not all(re.fullmatch(r"[0-9]+", word) for word in (pgn_text, priority, source, destination)):
            return None
        pgn, priority, source, destination = map(int, (pgn_text, priority, source, destination))
        if not (pgn in _N2K_PGNS and priority <= 7 and source <= 253 and destination == 255):
            return None
        if not re.fullmatch(r"[0-9]+(?:\\.[0-9]+)?", timer):
            return None
    else:
        return None'''
    t=one(t,old,new)
    t=one(t,'    return (pgn, payload) if len(payload) == 8 else None', '''    # 129029 is a multi-frame PGN. Accept only an already reassembled payload;
    # never mistake an isolated eight-byte CAN fragment for a complete fix.
    if pgn == 129029:
        return (pgn, payload) if 43 <= len(payload) <= 223 else None
    return (pgn, payload) if len(payload) == 8 else None''')
    t=one(t,'    def uint(offset, length, scale=1):', '''    if pgn == 129029:
        # SID(1), date(2), time(4), lat(8), lon(8): signed 1e-16 degrees.
        lat_raw = int.from_bytes(data[7:15], "little", signed=True)
        lon_raw = int.from_bytes(data[15:23], "little", signed=True)
        if lat_raw in ((1 << 63)-1, -(1 << 63)) or lon_raw in ((1 << 63)-1, -(1 << 63)):
            return pgn, {}
        lat, lon = lat_raw * 1e-16, lon_raw * 1e-16
        return pgn, {"lat": lat, "lon": lon} if abs(lat) <= 90 and abs(lon) <= 180 else {}
    def uint(offset, length, scale=1):''')
    t=one(t,'                if pgn == 129025:', '                if pgn in (129025, 129029):')
    t=one(t,'                if not fields:\n                    return', '''                if not fields:
                    return''')
    return t

def version(t):
    if '0.7.4' not in t or '0.7.5' in t: raise ValueError('Version must be 0.7.4')
    return t.replace('0.7.4','0.7.5',1)

def prepend(t):
    if 'v0.7.5' in t: raise ValueError('Already has v0.7.5 entry')
    return '''### v0.7.5 - Expedition position and four-field UDP envelope
- Decode Expedition four-field !PDGY,PGN,255,Base64 messages alongside the existing seven-field format.
- Support PGN 129025 and complete/reassembled PGN 129029 GNSS latitude/longitude as recent vessel position for wind observations.
- Do not treat incomplete 129029 fast-packet fragments or AIS target positions as the vessel's position. Existing 10-second position freshness and wind storage safeguards remain.
- No changes to existing UI, UDP receive configuration, observation schema or dependencies. Actual 129029 transport framing and onboard integration require testing.

'''+t

def issues(t):
    # Retain unresolved items and explicitly note remaining evidence gates.
    return t+'''\n### v0.7.5 position validation gates
- Verify whether Expedition emits PGN 129029 as a complete Base64 payload or as separate NMEA 2000 fast-packet CAN frames; fragmented frames are not yet reassembled.
- AIS PGNs describe AIS targets and must not be used as own-vessel position without independently verified own MMSI/source identity.
- Validate actual 129025/129029 position, true wind PGN 130306, freshness and stored observations onboard.
'''

def requirements(t):
    return '''# v0.7.5 requirements status
- Four-field Expedition !PDGY envelope supported; original seven-field envelope retained.
- PGN 129025 and complete PGN 129029 position accepted; fragmented 129029 frames and AIS own-vessel identity not yet supported.
- Position must be recent (10 seconds) for true-north wind observations; other behaviour unchanged.
- Target-device tests pending; no additional dependencies.

'''+t

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--apply',action='store_true');a=parser.parse_args()
    root=Path.cwd(); paths={f:root/f for f in FILES}
    missing=[f for f,p in paths.items() if not p.is_file()]
    if missing: raise SystemExit('Missing required files: '+', '.join(missing))
    raw={f:p.read_bytes() for f,p in paths.items()}
    src={f:b.decode('utf-8-sig') for f,b in raw.items()}
    changes=[live,version,version,prepend,prepend,issues,requirements]
    result={f:fn(src[f]) for f,fn in zip(FILES,changes)}
    ast.parse(result[FILES[0]]);ast.parse(result[FILES[1]])
    for f in FILES:
        if raw[f].startswith(b'\xef\xbb\xbf'):result[f]='\ufeff'+result[f]
        if b'\r\n' in raw[f]:result[f]=result[f].replace('\r\n','\n').replace('\n','\r\n')
    if not a.apply:
        print('DRY RUN PASSED: all source anchors and Python syntax checked. No files changed.')
        print('\n'.join(FILES));return
    backup=root/'.old'/'pre_0.7.5'
    if backup.exists():raise SystemExit('Backup exists, refusing overwrite: '+str(backup))
    for f in FILES:
        dest=backup/f;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw[f])
    for f in FILES:paths[f].write_bytes(result[f].encode('utf-8'))
    print('Updated seven files. Rollback originals: .old/pre_0.7.5/')
if __name__=='__main__':main()
