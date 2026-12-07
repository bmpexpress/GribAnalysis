import json
import struct
import tempfile
import threading
import unittest
import urllib.request
import zlib
from datetime import datetime, timezone
from pathlib import Path

from nightjar_weather.kap import decode_kap_png, inspect_kap
from nightjar_weather.providers import (
    AWC_PROVIDER,
    STATION_CATALOG,
    build_awc_url,
    parse_awc_json,
)
from nightjar_weather.server import Application, Handler, Server
from nightjar_weather.storage import Observation


def kap_fixture(path: Path) -> None:
    header = "\r\n".join([
        "! synthetic BSB fixture",
        "VER/2.0",
        "BSB/NA=Solent fixture,RA=4,2,DU=72",
        "KNP/SC=70000,GD=WGS 84,PR=MERCATOR,PP=0.00",
        "REF/1,0,0,51.0,-2.0",
        "REF/2,4,0,51.0,-1.0",
        "REF/3,4,2,50.0,-1.0",
        "REF/4,0,2,50.0,-2.0",
        "PLY/1,51.0,-2.0",
        "PLY/2,51.0,-1.0",
        "PLY/3,50.0,-1.0",
        "PLY/4,50.0,-2.0",
        "IFM/2",
        "RGB/1,10,20,30",
        "RGB/2,40,50,60",
        "RGB/3,70,80,90",
        "",
    ]).encode("latin-1")
    # depth=2; row 0 is encoded as the canonical continuation form 0x80 0x00.
    # Runs are colours 1x2, 2x2, then colour 3x4 on row 1.
    binary = bytes([2, 0x80, 0x00, 0x21, 0x41, 0x00, 0x01, 0x63, 0x00])
    path.write_bytes(header + b"\x1a\x00" + binary)


def png_rows(payload: bytes):
    position = 8
    chunks = {}
    while position < len(payload):
        length = struct.unpack(">I", payload[position:position + 4])[0]
        name = payload[position + 4:position + 8]
        chunks.setdefault(name, bytearray()).extend(payload[position + 8:position + 8 + length])
        position += 12 + length
    raw = zlib.decompress(bytes(chunks[b"IDAT"]))
    return raw


class StageFourATests(unittest.TestCase):
    def test_startup_without_saved_grib_folder_requests_ui_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            status = app.status()
            self.assertEqual(status["grib_folder"], "")
            self.assertFalse(status["grib_folder_available"])
            self.assertTrue(status["grib_folder_needs_selection"])
            self.assertIn("No GRIB folder is configured", status["grib_folder_message"])

    def test_stale_saved_grib_folder_starts_server_and_preserves_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "state"
            stale = root / "moved-gribs"
            first = Application(state)
            first.store.add_observations([Observation(
                "fixture", "CACHE", "Cached station", datetime.now(timezone.utc).isoformat(),
                50.8, -1.3, wind_speed_kn=12.0,
            )])
            first.store.set_setting("refresh_minutes", 17)
            first.store.set_setting("grib_folder", str(stale))
            first.store.connection.close()

            restarted = Application(state)
            server = Server(("127.0.0.1", 0), Handler, restarted)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                base = f"http://127.0.0.1:{server.server_address[1]}"
                with urllib.request.urlopen(base + "/api/status", timeout=3) as response:
                    status = json.load(response)
                with urllib.request.urlopen(base + "/", timeout=3) as response:
                    page = response.read().decode("utf-8")
            finally:
                server.shutdown()
                thread.join(timeout=3)
                server.server_close()

            self.assertEqual(status["grib_folder"], str(stale))
            self.assertFalse(status["grib_folder_available"])
            self.assertTrue(status["grib_folder_needs_selection"])
            self.assertEqual(status["refresh_minutes"], 17)
            self.assertEqual(status["stations"][0]["station_id"], "CACHE")
            self.assertIn('id="gribFolderNotice"', page)
            self.assertTrue(any(item["scope"] == "startup:grib_folder" for item in status["errors"]))

    def test_valid_external_grib_folder_is_saved_and_reused_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            state = root / "state"
            external = root / "external-gribs"
            external.mkdir()
            (external / "readme.txt").write_text("not a GRIB; ignored", encoding="utf-8")

            first = Application(state)
            self.assertEqual(first.scan_folder(str(external)), [])
            first.store.connection.close()

            restarted = Application(state)
            status = restarted.status()
            self.assertEqual(status["grib_folder"], str(external))
            self.assertTrue(status["grib_folder_available"])
            self.assertFalse(status["grib_folder_needs_selection"])
            self.assertIsNone(status["grib_folder_message"])

    def test_awc_metar_parser_uses_utc_and_canonical_units(self):
        station = next(item for item in STATION_CATALOG if item.provider == AWC_PROVIDER and item.station_id == "EGHI")
        payload = json.dumps([{
            "icaoId": "EGHI", "obsTime": 1796191200, "temp": 8.0,
            "wdir": 230, "wspd": 11, "wgst": 18, "altim": 1009.8,
            "lat": 50.9503, "lon": -1.3567,
        }])
        rows = parse_awc_json(payload, station)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row.provider, AWC_PROVIDER)
        self.assertTrue(row.observed_at.endswith("Z"))
        self.assertEqual(row.wind_speed_kn, 11.0)
        self.assertEqual(row.gust_kn, 18.0)
        self.assertEqual(row.pressure_hpa, 1009.8)
        self.assertEqual(row.air_temp_c, 8.0)

    def test_awc_url_is_bounded_and_requires_no_credentials(self):
        url = build_awc_url("EGHI", 72)
        self.assertEqual(url, "https://aviationweather.gov/api/data/metar?ids=EGHI&format=json&hours=48")
        self.assertNotIn("token", url.lower())
        self.assertNotIn("key", url.lower())

    def test_kap_header_and_rle_decode_to_browser_png(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "solent.kap"
            kap_fixture(path)
            chart = inspect_kap(path)
            self.assertEqual((chart.width, chart.height), (4, 2))
            self.assertEqual(chart.bounds, (-2.0, 50.0, -1.0, 51.0))
            self.assertEqual(chart.projection, "mercator")
            decoded, png = decode_kap_png(path)
            self.assertEqual(decoded.scale, 70000)
            self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertEqual(png_rows(png), b"\x00\x01\x01\x02\x02\x00\x03\x03\x03\x03")

    def test_application_indexes_kap_in_place_and_uses_calibration(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            chart_path = root / "charts" / "solent.kap"
            chart_path.parent.mkdir()
            kap_fixture(chart_path)
            app = Application(root / "state")
            status = app.configure_basemap({
                "folder": str(chart_path.parent), "selected": chart_path.name,
                "bounds": [-12, 47, 4, 56], "enabled": True,
            })
            self.assertEqual(status["format"], "KAP")
            self.assertEqual(status["bounds"], [-2.0, 50.0, -1.0, 51.0])
            self.assertEqual(status["projection"], "mercator")
            rendered = app.rendered_basemap_path(chart_path.name)
            self.assertTrue(rendered.is_file())
            self.assertEqual(rendered.suffix, ".png")
            self.assertEqual(chart_path.read_bytes()[:20], b"! synthetic BSB fixt")
            self.assertNotEqual(rendered.parent, chart_path.parent)
            report = json.loads(app.report().read_text(encoding="utf-8"))
            self.assertEqual(report["basemap"]["folder"], "")
            self.assertNotIn(str(chart_path.parent), json.dumps(report))


if __name__ == "__main__":
    unittest.main()
