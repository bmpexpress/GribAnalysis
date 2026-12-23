import hashlib
import os
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nightjar_weather.expedition_log import derive_ground_relative_wind
from nightjar_weather.replay import ReplayIndex, source_sha256
from nightjar_weather.server import Application, atomic_replace_with_retry
from unittest.mock import patch


def excel_serial(when):
    origin = datetime(1899, 12, 30, tzinfo=timezone.utc)
    return (when - origin).total_seconds() / 86400


def replay_fixture(path: Path):
    start = datetime(2026, 9, 13, 6, 31, 18, tzinfo=timezone.utc)
    lines = [
        "!Boat,Utc,AWS,AWA,TWS,TWD,Set,Drift,HDG,Lat,Lon,COG,SOG",
        "!boat,0,3,2,5,6,11,12,13,48,49,50,51",
        "!v12.6.6",
        f"0,{excel_serial(start):.12f},3,15,2,0,13,0,48,50.7,49,-1.4,50,0,51,5",
        f"0,{excel_serial(start + timedelta(seconds=10)):.12f},48,50.7001,49,-1.3998,5,10,6,350,11,90,12,2",
        f"0,{excel_serial(start + timedelta(minutes=3)):.12f},48,50.701,49,-1.398",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def kap_fixture(path: Path, west=-2.0, east=-1.0, south=50.0, north=51.0):
    header = "\r\n".join([
        "! synthetic BSB fixture", "VER/2.0", "BSB/NA=Fixture,RA=4,2,DU=72",
        "KNP/SC=70000,GD=WGS 84,PR=MERCATOR,PP=0.00",
        f"REF/1,0,0,{north},{west}", f"REF/2,4,0,{north},{east}",
        f"REF/3,4,2,{south},{east}", f"REF/4,0,2,{south},{west}",
        "IFM/2", "RGB/1,10,20,30", "RGB/2,40,50,60", "RGB/3,70,80,90", "",
    ]).encode("latin-1")
    binary = bytes([2, 0x80, 0x00, 0x21, 0x41, 0x00, 0x01, 0x63, 0x00])
    path.write_bytes(header + b"\x1a\x00" + binary)


class StageFiveTests(unittest.TestCase):
    def test_known_apparent_wind_vector_case(self):
        result = derive_ground_relative_wind({"aws": 15, "awa": 0, "hdg": 0,
                                               "sog": 5, "cog": 0})
        self.assertTrue(result["available"])
        self.assertEqual(result["method"], "apparent_plus_ground_velocity")
        self.assertAlmostEqual(result["speed_kn"], 10, places=3)
        self.assertAlmostEqual(result["direction_deg"], 0, places=2)

    def test_known_true_wind_plus_current_case_and_missing_inputs(self):
        result = derive_ground_relative_wind({"tws": 10, "twd": 0, "set": 90, "drift": 2})
        self.assertAlmostEqual(result["speed_kn"], (104 ** .5), places=3)
        self.assertAlmostEqual(result["direction_deg"], 348.69, places=2)
        missing = derive_ground_relative_wind({"tws": 10, "twd": 0})
        self.assertFalse(missing["available"])
        self.assertTrue(missing["missing_inputs"])

    def test_replay_index_is_persistent_sparse_and_source_immutable(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / "logfile.csv"; replay_fixture(source)
            before = (source.stat().st_size, source.stat().st_mtime_ns, source_sha256(source))
            index = ReplayIndex(root / "state" / "replay.db")
            first = index.index_copy(source)
            after = (source.stat().st_size, source.stat().st_mtime_ns, source_sha256(source))
            self.assertEqual(before, after)
            self.assertEqual(first["records_scanned"], 3)
            self.assertEqual(first["position_points"], 3)
            self.assertEqual(first["timestamp_gaps_over_60s"], 1)
            self.assertGreaterEqual(first["ground_wind_points"], 2)
            second = index.index_copy(source)
            self.assertTrue(second["cache_reused"])
            timeline = index.timeline(first["source_id"], first["first_utc"], 100)
            self.assertEqual(timeline["source_rows"], 3)
            self.assertEqual(len(timeline["points"]), 3)
            self.assertIsNone(timeline["points"][-1]["ground_speed_kn"])
            self.assertTrue(timeline["points"][-1]["missing_inputs"])

    def test_replay_start_and_source_restore_after_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / "logfile.csv"; replay_fixture(source)
            state = root / "state"; app = Application(state)
            configured = app.configure_replay({"path": str(source)})
            selected_start = configured["summary"]["first_utc"]
            app.configure_replay({"path": str(source), "start_utc": selected_start})
            restarted = Application(state)
            status = restarted.replay_status()
            self.assertTrue(status["configured"])
            self.assertEqual(status["start_utc"], selected_start)
            self.assertEqual(status["summary"]["source_sha256"], source_sha256(source))

    def test_store_serializes_concurrent_settings_and_status_reads(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            errors = []
            def worker(index):
                try:
                    for value in range(40):
                        app.store.set_setting(f"worker-{index}", value)
                        app.status()
                except Exception as exc:
                    errors.append(exc)
            with ThreadPoolExecutor(max_workers=8) as pool:
                list(pool.map(worker, range(8)))
            self.assertEqual(errors, [])

    def test_windows_style_replace_retries_and_preserves_old_destination_on_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); source = root / "new.tmp"; destination = root / "forecast.grib2"
            source.write_text("new"); destination.write_text("old")
            calls = []
            def briefly_locked(path, target):
                calls.append(1)
                if len(calls) < 3:
                    raise PermissionError(32, "sharing violation")
                os.replace(path, target)
            with patch.object(Path, "replace", briefly_locked):
                atomic_replace_with_retry(source, destination, attempts=4, delay=0)
            self.assertEqual(destination.read_text(), "new")
            self.assertEqual(len(calls), 3)

            source.write_text("blocked"); destination.write_text("usable")
            with patch.object(Path, "replace", side_effect=PermissionError(32, "sharing violation")):
                with self.assertRaises(PermissionError):
                    atomic_replace_with_retry(source, destination, attempts=2, delay=0)
            self.assertEqual(destination.read_text(), "usable")
            self.assertTrue(source.exists())

    def test_basemap_index_reuses_unchanged_charts_and_returns_viewport_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); charts = root / "charts"; charts.mkdir()
            kap_fixture(charts / "west.kap", -2.0, -1.0)
            kap_fixture(charts / "east.kap", -1.0, 0.0)
            state = root / "state"; app = Application(state)
            app.store.set_setting("basemap_folder", str(charts))
            first = app.index_basemaps()
            self.assertEqual(first["reindexed_count"], 2)
            second = app.index_basemaps()
            self.assertEqual(second["reused_count"], 2)
            self.assertEqual(second["reindexed_count"], 0)
            app.store.set_setting("basemap_select_all", True)
            app.store.set_setting("basemap_enabled", True)
            app.store.set_setting("basemap_analysis_bounds", [-2.0, 50.0, 0.0, 51.0])
            tiles = app.basemap_tiles([-1.3, 50.2, -0.2, 50.8], 200)
            self.assertEqual(tiles["visible_at_scale"], 2)
            self.assertTrue(any(tile["bounds"][2] == 0.0 for tile in tiles["tiles"]))
            self.assertFalse(tiles["truncated"])

    def test_stage5_controls_remain_available_in_the_map_first_workspace(self):
        page = (Path(__file__).parents[1] / "src/nightjar_weather/web/index.html").read_text()
        self.assertIn('id="forecastWindow"', page)
        self.assertIn('id="sourceWindow"', page)
        self.assertNotIn('class="panel observation-panel"', page)
        for element_id in ("replayPath", "layerMenus", "directionChart"):
            self.assertIn(f'id="{element_id}"', page)
        self.assertNotIn('id="histogram"', page)


if __name__ == "__main__":
    unittest.main()
