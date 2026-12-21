"""Guarded incremental v0.7.6 patch. Dry-run by default; --apply writes with .old backups."""
from pathlib import Path
import argparse,ast
FILES=['src/nightjar_weather/live_expedition.py','src/nightjar_weather/web/app.js','src/nightjar_weather/web/index.html','src/nightjar_weather/__init__.py','pyproject.toml','CHANGELOG.md','AI_CONTEXT.md','Known_Issues.md']
def one(t,a,b):
    if t.count(a)!=1:raise ValueError('Unexpected baseline at '+repr(a[:80]))
    return t.replace(a,b,1)
def live(t):
    t=one(t,'129025, 129026, 129029, 130306}', '129025, 129026, 129029, 129291, 128259, 130306}')
    t=one(t,'    if pgn == 129029:\n        return (pgn, payload) if 43 <= len(payload) <= 223 else None', '    if pgn == 129029:\n        return (pgn, payload) if 43 <= len(payload) <= 223 else None') if False else t
    t=one(t,'    elif pgn == 129026:', '''    elif pgn == 129291:
        # Only true-north set reference is safe for vector calculations.
        if (data[1] & 3) == 0:
            values = {"set": angle(2), "drift": uint(4, 2, 0.01 * KNOTS_PER_MPS)}
    elif pgn == 128259:
        values = {"stw": uint(1, 2, 0.01 * KNOTS_PER_MPS)}
    elif pgn == 129026:''')
    t=one(t,'        if reference in (0, 2):', '        if reference in (0, 2, 3, 4):')
    t=one(t,'            else:\n                values = {"aws": speed, "awa": direction}', '''            elif reference == 2:
                values = {"aws": speed, "awa": direction}
            else:
                # True wind relative to vessel (3) or water (4).
                # Preserve reference; no conversion without valid heading.
                values = {"boat_tws": speed, "boat_twa": direction,
                          "boat_wind_reference": reference}''')
    t=one(t,'                self.values.update(fields)\n                observation = None', '''                self.values.update(fields)
                if pgn == 130306 and fields.get("boat_wind_reference") in (3, 4):
                    # True heading from PGN 127250, not magnetic heading.
                    heading = self.values.get("hdg")
                    if heading is not None and fields.get("boat_twa") is not None:
                        fields = {"tws": fields["boat_tws"],
                                  "twd": (heading + fields["boat_twa"]) % 360}
                        # Water-relative wind (reference 4) must not be
                        # stored as ground wind without vector correction.
                        if self.values.get("boat_wind_reference") == 4:
                            fields = {}
                        else:
                            self.values.update(fields)
                observation = None''')
    t=one(t,'tick - self._pgn_position_at <= 10','tick - self._pgn_position_at <= 60')
    t=one(t,'with a position received within 10 seconds.', 'with a position received within 60 seconds.')
    return t
def js(t):
    t=one(t,'\\nHEX: ${p.hex}', '')
    marker="$('#toggleExpeditionRaw').onclick="
    insert="""$('#copyExpeditionRaw').onclick=async()=>{try{await navigator.clipboard.writeText($('#expeditionRawText').textContent);toast('Raw Expedition data copied')}catch(error){toast('Clipboard unavailable: '+error.message)}};
"""
    return one(t,marker,insert+marker)
def html(t):
    return one(t,'<button id="toggleExpeditionRaw"', '<button id="copyExpeditionRaw" class="compact secondary" type="button">Copy raw data</button><button id="toggleExpeditionRaw"')
def version(t):
    if '0.7.5' not in t or '0.7.6' in t:raise ValueError('Expected v0.7.5 metadata')
    return t.replace('0.7.5','0.7.6',1)
def docs(t):
    if 'v0.7.6' in t:raise ValueError('Already documented')
    return '''### v0.7.6 - Expedition decoding diagnostics and relative wind
- Decode PGN 128259 speed through water and 129291 true-north set/drift; retain raw diagnostics for unsupported proprietary PGNs.
- Decode PGN 130306 true-boat-relative wind with a true-heading reference; water-relative wind is not mislabelled as ground wind.
- Extend own-position validity to 60 seconds. Raw viewer omits HEX and provides clipboard copy.
- Proprietary PGN 126720 manufacturer-specific payload decoding, multi-frame navigation PGNs and validated water-to-ground wind correction remain outstanding pending protocol evidence.

'''+t
def issues(t):
    return t+'''\n### v0.7.6 unresolved integration
- Decode Garmin/Expedition-specific PGN 126720 only after manufacturer/subprotocol and field mapping are verified from captures.
- Add water-relative-to-ground wind vector conversion once heading, true-north set/drift and reference semantics are validated.
- Extend complete PGN 129284 and 129301 navigation data parsing with separate waypoint and vessel-position fields; never substitute waypoint coordinates for boat position.
'''
def main():
    a=argparse.ArgumentParser();a.add_argument('--apply',action='store_true');args=a.parse_args();root=Path.cwd()
    paths={f:root/f for f in FILES};missing=[f for f,p in paths.items() if not p.is_file()]
    if missing:raise SystemExit('Missing '+', '.join(missing))
    raw={f:p.read_bytes() for f,p in paths.items()};src={f:b.decode('utf-8-sig') for f,b in raw.items()}
    functions=[live,js,html,version,version,docs,docs,issues]
    updated={f:fn(src[f]) for f,fn in zip(FILES,functions)}
    ast.parse(updated[FILES[0]]);ast.parse(updated[FILES[3]])
    for f in FILES:
        if raw[f].startswith(b'\xef\xbb\xbf'):updated[f]='\ufeff'+updated[f]
        if b'\r\n' in raw[f]:updated[f]=updated[f].replace('\r\n','\n').replace('\n','\r\n')
    if not args.apply:print('DRY RUN PASSED; no files modified');print('\n'.join(FILES));return
    backup=root/'.old'/'pre_0.7.6'
    if backup.exists():raise SystemExit('Backup exists; refusing overwrite')
    for f in FILES:
        dest=backup/f;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(raw[f])
    for f in FILES:paths[f].write_bytes(updated[f].encode('utf-8'))
    print('Updated eight files; backups in .old/pre_0.7.6')
if __name__=='__main__':main()
