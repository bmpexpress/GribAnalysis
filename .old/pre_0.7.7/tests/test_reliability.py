from datetime import datetime, timezone
from pathlib import Path
from unittest import mock
import tempfile
import time
import unittest

from nightjar_weather.grib2 import Field, Grid, GribFile
from nightjar_weather.server import Application


UTC = timezone.utc


def usable_grib(path: Path) -> GribFile:
    when = datetime(2026, 12, 2, 12, tzinfo=UTC)
    grid = Grid(0, 1, 1, 1, 50.0, -1.0, 50.0, -1.0, 1.0, 1.0, 0)
    fields = [
        Field(0, 2, 2, "U wind component", "m/s", when, when, 0, 103, 10, grid, 0, [3.0], None),
        Field(0, 2, 3, "V wind component", "m/s", when, when, 0, 103, 10, grid, 0, [4.0], None),
    ]
    return GribFile(path, 98, "Fixture", when, fields, [])


class ReliabilityRegressionTests(unittest.TestCase):
    def test_constructor_does_not_decode_retained_gribs_before_server_can_open(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state"
            imports = state / "imports"
            imports.mkdir(parents=True)
            (imports / "retained.grb2").write_bytes(b"GRIB" + b"A" * 32)
            with mock.patch("nightjar_weather.server.inspect_file") as inspect:
                app = Application(state)
            inspect.assert_not_called()
            self.assertEqual(app.files, {})

    def test_unchanged_scan_reuses_decoded_cache(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "gribs"
            folder.mkdir()
            source = folder / "same.grb2"
            source.write_bytes(b"GRIB" + b"A" * 32)
            app = Application(root / "state")
            with mock.patch("nightjar_weather.server.inspect_file", side_effect=lambda path: usable_grib(Path(path))) as inspect:
                first = app.scan_folder(str(folder))
                second = app.scan_folder(str(folder))
            self.assertEqual(first[0]["scan_status"], "loaded")
            self.assertEqual(second[0]["scan_status"], "unchanged")
            self.assertEqual(inspect.call_count, 1)

    def test_same_name_replacement_is_detected_by_content_fingerprint(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "gribs"
            folder.mkdir()
            source = folder / "same.grb2"
            app = Application(root / "state")
            with mock.patch("nightjar_weather.server.inspect_file", side_effect=lambda path: usable_grib(Path(path))):
                source.write_bytes(b"GRIB" + b"A" * 64)
                first = app.scan_folder(str(folder))
                source.write_bytes(b"GRIB" + b"B" * 64)
                second = app.scan_folder(str(folder))
            self.assertEqual(first[0]["scan_status"], "loaded")
            self.assertEqual(second[0]["scan_status"], "replaced")
            self.assertNotEqual(first[0]["fingerprint"], second[0]["fingerprint"])

    def test_progress_reports_task_filename_and_measurement(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            app._set_task("fixture", label="Decode forecasts", filename="run.grb2",
                          completed=2, total=5, state="running")
            task = app.status()["tasks"][0]
            self.assertEqual(task["filename"], "run.grb2")
            self.assertEqual((task["completed"], task["total"]), (2, 5))

    def test_zero_coverage_is_excluded_from_comparison_not_inventory(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            path = Path(tmp) / "outside.grb2"
            item = usable_grib(path)
            key = str(path.resolve())
            app.files[key] = item
            app.file_meta[key] = {"fingerprint": "fixture", "source_name": path.name,
                                  "batch_id": "fixture", "imported_at": item.reference_time.isoformat()}
            app.store.add_observations([])
            comparison = app.comparison("62103", 3, now=item.reference_time)
            self.assertEqual(comparison["forecasts"], {})
            self.assertEqual(comparison["evidence"]["models"], [])
            self.assertEqual(len(comparison["evidence"]["zero_coverage_excluded"]), 1)
            self.assertEqual(len(app.status()["files"]), 1)


if __name__ == "__main__":
    unittest.main()
