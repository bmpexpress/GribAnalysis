"""Regression checks for the v0.7.1 update."""
import base64
import json
import struct
import socket
from support import TemporaryDirectory
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nightjar_weather.live_expedition import LiveExpedition, decode_n2k_line
from nightjar_weather.server import Application


class MemoryStore:
    def __init__(self):
        self.items = []

    def add_observations(self, rows):
        self.items.extend(rows)

    def add_track_point(self, *point):
        pass


class V071Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).parents[1]
        cls.page = (root / "src/nightjar_weather/web/index.html").read_text(encoding="utf-8")
        cls.script = (root / "src/nightjar_weather/web/app.js").read_text(encoding="utf-8")
        cls.styles = (root / "src/nightjar_weather/web/styles.css").read_text(encoding="utf-8")

    def test_native_pickers_and_latest_only_controls(self):
        for identifier in ('chooseGribFolder', 'chooseBasemapFolder', 'fileInput', 'scanLatestOnly'):
            self.assertIn('id="' + identifier + '"', self.page)
        self.assertIn('/api/choose-folder', self.script)
        self.assertIn('latest_only:', self.script)
        self.assertIn('latest_only=body.get("latest_only") is True', Path(__file__).parents[1].joinpath('src/nightjar_weather/server.py').read_text(encoding="utf-8"))

    def test_explicit_udp_mode_and_unsaved_field_preservation(self):
        self.assertIn('value="udp_listener"', self.page)
        self.assertIn("state.expeditionEditing=true", self.script)
        self.assertIn("if(!state.expeditionEditing)", self.script)
        self.assertIn('udp_listener', self.script)

    def test_forecast_panel_hide_drag_and_restore(self):
        self.assertIn('id="hideLayerPanel"', self.page)
        self.assertIn('layer-drag-handle', self.page)
        self.assertIn('nightjar:layer-geometry', self.script)
        self.assertIn('nightjar:layer-hidden', self.script)
        self.assertIn('.layer-panel[hidden]', self.styles)

    def test_toolbar_accessibility_and_order(self):
        front = self.page.split('<details class="window-picker">')[0]
        self.assertLess(front.index('data-window-target="forecastWindow"'), front.index('data-window-target="liveWeatherWindow"'))
        self.assertLess(front.index('data-window-target="liveWeatherWindow"'), front.index('data-window-target="analysisWindow"'))
        for title in ('Forecasts', 'Live Weather', 'Analysis', 'Scoring matrix', 'Stations', 'Basemap'):
            self.assertIn('aria-label="' + title + '"', front)

    def test_udp_bind_validation(self):
        live = LiveExpedition(MemoryStore())
        with self.assertRaisesRegex(ValueError, 'port'):
            live.configure({'mode': 'udp_listener', 'port': 0})

    def test_latest_only_scan_imports_newest_model_run(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / 'forecasts'
            folder.mkdir()
            for name in ('older.grb2', 'newer.grb2', 'other.grb2'):
                (folder / name).write_bytes(b'GRIB' + b'0' * 16)
            app = Application(base / 'state')
            imported = []

            def inspect(path, fingerprint):
                name = Path(path).name
                hour = {'older.grb2': 2, 'newer.grb2': 4, 'other.grb2': 1}[name]
                return SimpleNamespace(model='wind' if name != 'other.grb2' else 'wave',
                                       reference_time=datetime(2026, 12, 1, hour, tzinfo=timezone.utc))

            def import_file(path, **kwargs):
                imported.append(Path(path).name)
                return {'name': Path(path).name, 'scan_status': 'loaded'}

            with patch.object(app, '_file_fingerprint', side_effect=lambda path: str(path)), \
                 patch.object(app, '_inspect_cached', side_effect=inspect), \
                 patch.object(app, 'import_grib', side_effect=import_file):
                results = app.scan_folder(str(folder), latest_only=True)
            self.assertEqual(set(imported), {'newer.grb2', 'other.grb2'})
            self.assertEqual([x['name'] for x in results if x['scan_status'] == 'skipped_older_run'],
                             ['older.grb2'])

    def test_udp_listener_receives_read_only_line_without_tcp_connection(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.bind(('127.0.0.1', 0))
                port = probe.getsockname()[1]
            live = LiveExpedition(MemoryStore())
            try:
                live.configure({'mode': 'udp_listener', 'host': '127.0.0.1', 'port': port})
                for _ in range(100):
                    if live.public_status()['connected']:
                        break
                    time.sleep(.01)
                self.assertTrue(live.public_status()['connected'])
                sender.sendto(b'tws=12.5,twd=270\n', ('127.0.0.1', port))
                for _ in range(100):
                    if live.public_status()['messages']:
                        break
                    time.sleep(.01)
                public = live.public_status()
                self.assertEqual(public['values']['tws'], 12.5)
                self.assertEqual(public['values']['twd'], 270)
                self.assertIsNotNone(public['last_message_at'])
                self.assertTrue(public['read_only'])
            finally:
                live.stop()


class Nmea2000Tests(unittest.TestCase):
    @staticmethod
    def standard(pgn, payload):
        return f"(1.0) can0 {(2 << 26) | (pgn << 8) | 35:08X}#{payload.hex()}"

    def test_gateway_and_candump_decode_identical_position(self):
        payload = struct.pack('<ii', 506000000, -11200000)
        standard = self.standard(129025, payload)
        yacht = '!PDGY,129025,2,35,255,481.706,' + base64.b64encode(payload).decode()
        expected = decode_n2k_line(standard, 'n2k_standard')
        self.assertEqual(expected, decode_n2k_line(yacht, 'n2k_digital_yacht'))
        self.assertAlmostEqual(expected[1]['lat'], 50.6)
        self.assertAlmostEqual(expected[1]['lon'], -1.12)
        self.assertIsNone(decode_n2k_line(yacht, 'n2k_standard'))
        self.assertIsNone(decode_n2k_line(yacht[:-1] + '*', 'n2k_digital_yacht'))

    def test_wind_references_heading_course_and_depth(self):
        def decode(pgn, payload):
            return decode_n2k_line(self.standard(pgn, payload), 'n2k_standard')[1]
        wind = struct.pack('<BHHBBB', 1, 1000, 15708, 0xFA, 255, 255)
        apparent = decode(130306, wind)
        self.assertAlmostEqual(apparent['aws'], 19.4384449244)
        self.assertAlmostEqual(apparent['awa'], 90, places=2)
        self.assertNotIn('twd', apparent)
        self.assertEqual(decode(130306, wind[:5] + bytes([0xF9]) + wind[6:]), {})
        self.assertEqual(decode(130306, bytes([255]) * 8), {})
        heading = decode(127250, struct.pack('<BHHHB', 1, 15708, 0x7FFF, 0x7FFF, 0xFC))
        self.assertAlmostEqual(heading['hdg'], 90, places=2)
        course = decode(129026, struct.pack('<BBHHH', 1, 0xFC, 15708, 200, 0xFFFF))
        self.assertAlmostEqual(course['cog'], 90, places=2)
        self.assertAlmostEqual(course['sog'], 3.8876889849)
        self.assertAlmostEqual(decode(128267, struct.pack('<BIhB', 1, 1250, 200, 255))['depth_m'], 12.5)

    def test_only_fresh_position_and_true_north_wind_produce_observation(self):
        store = MemoryStore()
        live = LiveExpedition(store)
        live.config['input_format'] = 'n2k_standard'
        position = self.standard(129025, struct.pack('<ii', 506000000, -11200000))
        wind = self.standard(130306, struct.pack('<BHHBBB', 1, 1000, 15708, 0xF8, 255, 255))
        with patch('nightjar_weather.live_expedition.time.monotonic', side_effect=[100, 101, 102, 162]):
            live._record_line(wind)
            live._record_line(position)
            live._record_line(wind)
            live._record_line(wind)
        self.assertEqual(len(store.items), 1)
        self.assertEqual(store.items[0].quality, 'nmea2000-live-true-north')
        self.assertTrue(live.public_status()['read_only'])

if __name__ == '__main__':
    unittest.main()
