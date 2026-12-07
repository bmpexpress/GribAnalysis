import json
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from nightjar_weather.providers import (
    AWC_PROVIDER,
    MET_EIREANN_PROVIDER,
    STATION_CATALOG,
    parse_met_eireann_json,
)
from nightjar_weather.server import Application
from nightjar_weather.storage import Observation


def kap_fixture(path: Path, west=-2.0, south=50.0, east=-1.0, north=51.0):
    header = "\r\n".join([
        "VER/2.0", "BSB/NA=tile,RA=4,2,DU=72",
        "KNP/SC=70000,GD=WGS 84,PR=MERCATOR,PP=0.00",
        f"REF/1,0,0,{north},{west}", f"REF/2,4,0,{north},{east}",
        f"REF/3,4,2,{south},{east}", f"REF/4,0,2,{south},{west}",
        "IFM/2", "RGB/1,10,20,30", "RGB/2,40,50,60", "RGB/3,70,80,90", "",
    ]).encode("latin-1")
    path.write_bytes(header + b"\x1a\x00" + bytes([2, 0x80, 0x00, 0x21, 0x41, 0, 1, 0x63, 0]))


def fake_grib(path: Path, direction=1):
    when = datetime(2026, 12, 2, 0, tzinfo=timezone.utc)
    field = SimpleNamespace(valid_time=when, name="wind", values=[1.0], discipline=0,
                            category=2, parameter=2)
    return SimpleNamespace(path=path, model="Fixture", centre=1, reference_time=when,
                           fields=[field], extent=(-2, 50, -1, 51), map_times=[when], warnings=[],
                           wind_at=lambda lat, lon, at: {"valid_time": when.isoformat(),
                               "speed_kn": 10.0, "direction_deg": direction,
                               "u_ms": 1.0, "v_ms": 1.0},
                           map_layer=lambda at: {"kind": "wind", "points": []})


class V041Tests(unittest.TestCase):
    def test_seven_station_baseline_is_preserved_and_confirmed_feeds_are_added(self):
        ids = {station.station_id for station in STATION_CATALOG}
        self.assertTrue({"M2", "M3", "M5", "62103", "62107", "EGHI", "EGHH"} <= ids)
        self.assertTrue({"EICK", "EGJB", "EGJJ", "EGHE", "valentia", "roches-point"} <= ids)
        self.assertFalse({"Bramblemet", "Chimet"} & ids)

    def test_met_eireann_rows_are_converted_from_dublin_time_to_utc(self):
        station = next(item for item in STATION_CATALOG if item.station_id == "roches-point")
        payload = json.dumps([{"date": "16-05-2026", "reportTime": "12:00",
                               "windSpeed": "17", "windGust": "22",
                               "cardinalWindDirection": "NW", "windDirection": 315,
                               "pressure": "1011", "temperature": "10"}])
        row = parse_met_eireann_json(payload, station)[0]
        self.assertEqual(row.provider, MET_EIREANN_PROVIDER)
        self.assertEqual(row.observed_at, "2026-05-16T11:00:00Z")
        self.assertEqual(row.wind_speed_kn, 17.0)
        self.assertEqual(row.wind_direction_deg, 315.0)
        self.assertIn("not-quality-controlled", row.quality)

    def test_direction_matching_wraps_at_north_without_dropping_speed(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            now = datetime(2026, 12, 2, 0, tzinfo=timezone.utc)
            app.store.add_observations([Observation(
                AWC_PROVIDER, "EGHI", "Southampton Airport", now.isoformat(),
                50.95, -1.35, wind_speed_kn=10, wind_direction_deg=359,
                quality="provider-real-time")])
            path = Path(tmp) / "direction.grb2"
            item = fake_grib(path, direction=1)
            key = str(path.resolve())
            app.files[key] = item
            app.file_meta[key] = {"fingerprint": "fixture", "source_name": path.name,
                                  "batch_id": "batch", "imported_at": now.isoformat()}
            result = app.comparison("EGHI", 3, now=now)
            row = next(iter(result["forecasts"].values()))[0]
            summary = result["evidence"]["models"][0]
            self.assertEqual(row["signed_direction_error_deg"], 2.0)
            self.assertEqual(summary["mean_absolute_angular_error_deg"], 2.0)
            self.assertEqual(summary["sample_count"], 1)

    def test_same_name_failed_replacement_retains_previous_usable_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); folder = root / "gribs"; folder.mkdir()
            source = folder / "same.grb2"; source.write_bytes(b"GRIB" + b"A" * 32)
            app = Application(root / "state")

            def inspect(path):
                if b"BAD" in Path(path).read_bytes():
                    raise ValueError("replacement is invalid")
                return fake_grib(Path(path))

            with mock.patch("nightjar_weather.server.inspect_file", side_effect=inspect):
                first = app.scan_folder(str(folder))
                self.assertEqual(first[0]["scan_status"], "loaded")
                source.write_bytes(b"GRIBBAD" + b"B" * 32)
                second = app.scan_folder(str(folder))
            self.assertEqual(second[0]["scan_status"], "replacement_failed")
            self.assertTrue(second[0]["previous_usable_retained"])
            summary = app.status()["files"][0]
            self.assertTrue(summary["previous_usable"])
            self.assertIn("replacement is invalid", summary["replacement_error"])

    def test_grib_and_batch_exclusions_persist_without_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            path = Path(tmp) / "keep.grb2"; path.write_bytes(b"GRIB" + b"A" * 32)
            item = fake_grib(path); key = str(path.resolve())
            app.files[key] = item
            app.file_meta[key] = {"fingerprint": "abc", "source_name": path.name,
                                  "batch_id": "B1", "imported_at": "2026-12-02T00:00:00+00:00"}
            app.store.set_setting("excluded_grib_paths", [key])
            self.assertFalse(app.status()["files"][0]["included"])
            self.assertEqual(app._included_files(), [])
            self.assertTrue(path.exists())
            app.store.set_setting("excluded_grib_paths", [])
            app.store.set_setting("excluded_grib_batches", ["B1"])
            self.assertFalse(app.status()["files"][0]["included"])
            restarted = Application(Path(tmp) / "state")
            self.assertIn("B1", restarted.store.get_setting("excluded_grib_batches", []))

    def test_select_all_indexes_only_intersecting_calibrated_kap_tiles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); charts = root / "charts"; charts.mkdir()
            kap_fixture(charts / "solent.kap", -2, 50, -1, 51)
            kap_fixture(charts / "remote.kap", 10, 60, 11, 61)
            (charts / "uncalibrated.png").write_bytes(b"png")
            app = Application(root / "state")
            result = app.configure_basemap({"folder": str(charts), "select_all": True,
                "analysis_bounds": [-3, 49, 0, 52], "enabled": True})
            self.assertEqual([tile["name"] for tile in result["tiles"]], ["solent.kap"])
            self.assertEqual(result["intersecting_count"], 1)
            self.assertEqual(result["skipped_count"], 1)
            self.assertEqual(result["coverage"], [-2.0, 50.0, -1.0, 51.0])


if __name__ == "__main__":
    unittest.main()
