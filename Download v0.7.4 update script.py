"""Guarded v0.7.4 patch for existing GribAnalysis repo. Run from repo root."""
from pathlib import Path
import argparse
import ast

FILES = ['src/nightjar_weather/live_expedition.py', 'src/nightjar_weather/web/app.js', 'src/nightjar_weather/web/index.html', 'src/nightjar_weather/__init__.py', 'pyproject.toml', 'CHANGELOG.md', 'AI_CONTEXT.md', 'Known_Issues.md']

def replace_one(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Expected exactly one matching source anchor: ' + repr(old[:100]))
    return text.replace(old, new, 1)

def live(t):
    t = replace_one(t, 'from dataclasses import dataclass', 'from collections import deque\nfrom dataclasses import dataclass')
    t = replace_one(t, '        self._pgn_position_at: float | None = None', '        self._pgn_position_at: float | None = None\n        self.raw_packets = deque(maxlen=30)\n        self.raw_received = 0\n        self.raw_rejected = 0')
    t = replace_one(t, '            payload["read_only"] = True', '''            payload["raw_diagnostics"] = {"received": self.raw_received,
                "unparsed_lines": self.raw_rejected, "recent": list(self.raw_packets)}
            payload["read_only"] = True''')
    t = replace_one(t, '            self.status = LiveStatus(configured=clean["enabled"], mode=mode,', '''            self.raw_packets.clear()
            self.raw_received = 0
            self.raw_rejected = 0
            self.status = LiveStatus(configured=clean["enabled"], mode=mode,''')
    t = replace_one(t, '''                        for line in packet.decode("utf-8", errors="replace").splitlines():
                            self._record_line(line)''', '''                        # Capture bounded volatile UDP evidence before parsing.
                        lines = packet.decode("utf-8", errors="replace").splitlines()
                        with self.lock:
                            self.raw_received += 1
                            entry = {"utc": datetime.now(timezone.utc).isoformat(),
                                     "source": f"{_address[0]}:{_address[1]}",
                                     "bytes": len(packet),
                                     "preview": packet[:256].decode("utf-8", errors="replace"),
                                     "hex": packet[:64].hex(" "),
                                     "truncated": len(packet) > 256,
                                     "lines": len(lines), "parsed": 0}
                            self.raw_packets.append(entry)
                        for line in lines:
                            with self.lock:
                                before = self.status.messages
                            self._record_line(line)
                            with self.lock:
                                if self.status.messages > before:
                                    entry["parsed"] += 1
                                else:
                                    self.raw_rejected += 1''')
    return t

def html(t):
    return replace_one(t, '<small id="liveExpeditionStatus">Live acquisition is off.</small>', '''<small id="liveExpeditionStatus">Live acquisition is off.</small><button id="toggleExpeditionRaw" class="compact secondary" type="button" aria-expanded="false" aria-controls="expeditionRawPanel">View raw incoming data</button><section id="expeditionRawPanel" hidden aria-label="Raw Expedition UDP diagnostics"><small>Last 30 UDP packets, up to 256 preview bytes each. Volatile memory only.</small><pre id="expeditionRawText" style="white-space:pre-wrap;overflow-wrap:anywhere;max-height:320px;overflow:auto">No UDP packets received.</pre></section>''')

def js(t):
    insertion = r'''function renderExpeditionRaw(raw){
  if($('#expeditionRawPanel').hidden)return;
  const rows=raw?.recent||[];
  const summary=`UDP packets: ${raw?.received||0} | Unparsed lines: ${raw?.unparsed_lines||0} | Recent: ${rows.length}`;
  $('#expeditionRawText').textContent=summary+'\n'+(rows.length?rows.map(p=>
    `[${p.utc}] ${p.source} | ${p.bytes} bytes | ${p.lines} lines, ${p.parsed} parsed${p.truncated?' (truncated)':''}\nTEXT: ${p.preview}\nHEX: ${p.hex}`).join('\n\n'):'No UDP packets received yet. Check local 127.0.0.1:1456.');
}
$('#toggleExpeditionRaw').onclick=()=>{const panel=$('#expeditionRawPanel');panel.hidden=!panel.hidden;$('#toggleExpeditionRaw').setAttribute('aria-expanded',String(!panel.hidden));$('#toggleExpeditionRaw').textContent=panel.hidden?'View raw incoming data':'Hide raw incoming data';if(!panel.hidden)renderExpeditionRaw(state.liveExpedition?.raw_diagnostics)};
'''
    t = replace_one(t, 'function toggleLiveSettings(){', insertion+'function toggleLiveSettings(){')
    return replace_one(t, 'state.liveExpedition=live;const config=', 'state.liveExpedition=live;renderExpeditionRaw(live.raw_diagnostics);const config=')

def version(t):
    if '0.7.4' in t or '0.7.3' not in t: raise ValueError('Unexpected version metadata')
    return t.replace('0.7.3', '0.7.4', 1)

def docs(t):
    if '## v0.7.4' in t: raise ValueError('Already documented')
    return '''## v0.7.4 - Raw UDP diagnostics
- Expedition Sources includes a read-only raw UDP viewer with source IP:port, UTC receipt time, packet size, capped text and hex previews, and parsed-line counts.
- UDP packet counts are independent of parsed messages. Unparsed lines are counted separately.
- Last 30 packets only, held in memory; cleared on reconfiguration. UDP bind, decoder and storage logic unchanged.
- Live Expedition hardware validation remains outstanding. No dependency changes.

'''+t

def issues(t):
    return t+'\n## v0.7.4 diagnostic follow-up\n- Validate actual Expedition UDP payload format against selected parser and check complete wind/position observations using the new raw viewer.\n'

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--apply',action='store_true')
    args=parser.parse_args()
    root=Path.cwd()
    paths={name:root/name for name in FILES}
    missing=[name for name,p in paths.items() if not p.is_file()]
    if missing: raise SystemExit('Missing: '+', '.join(missing))
    original={name:p.read_bytes() for name,p in paths.items()}
    content={name:data.decode('utf-8-sig') for name,data in original.items()}
    transforms=[live,js,html,version,version,docs,docs,issues]
    updated={name:fn(content[name]) for name,fn in zip(FILES,transforms)}
    ast.parse(updated[FILES[0]])
    ast.parse(updated[FILES[3]])
    for name in FILES:
        if original[name].startswith(b'\xef\xbb\xbf'): updated[name]='\ufeff'+updated[name]
        if b'\r\n' in original[name]: updated[name]=updated[name].replace('\r\n','\n').replace('\n','\r\n')
    if not args.apply:
        print('DRY RUN OK: all anchors found and Python syntax parsed. No files changed.')
        print('\n'.join(FILES))
        return
    backup=root/'.old'/'pre_0.7.4'
    if backup.exists(): raise SystemExit('Backup exists; refusing to overwrite: '+str(backup))
    for name in FILES:
        p=backup/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(original[name])
    for name in FILES: paths[name].write_bytes(updated[name].encode('utf-8'))
    print('Updated 8 files. Original files saved under .old/pre_0.7.4/')

if __name__=='__main__': main()
