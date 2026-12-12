"""Regression checks for the v0.7.1 update."""
import json
import socket
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from nightjar_weather.live_expedition import LiveExpedition
from nightjar_weather.server import Application


class MemoryStore:
    def __init__(self):
        self.items = []

    def add_observations(self, rows):
        self.items.extend(rows)


class V071Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        root = Path(__file__).parents[1]
        cls.page = (root / "src/nightjar_weather/web/index.html").read_text()
        cls.script = (root / "src/nightjar_weather/web/app.js").read_text()
        cls.styles = (root / "src/nightjar_weather/web/styles.css").read_text()

    def test_native_pickers_and_latest_only_controls(self):
        for identifier in ('chooseGribFolder', 'chooseBasemapFolder', 'fileInput', 'scanLatestOnly'):
            self.assertIn('id="' + identifier + '"', self.page)
        self.assertIn('/api/choose-folder', self.script)
        self.assertIn('latest_only:', self.script)
        self.assertIn('latest_only=body.get("latest_only") is True', Path(__file__).parents[1].joinpath('src/nightjar_weather/server.py').read_text())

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
        with tempfile.TemporaryDirectory() as tmp:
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


if __name__ == '__main__':
    unittest.main()
