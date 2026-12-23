from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
import tempfile
import unittest

from nightjar_weather.grib2 import Field, Grid, GribFile
from nightjar_weather.server import Application, MAP_PRESETS


UTC = timezone.utc


def field(code, name, units, when, values):
    discipline, category, parameter = code
    grid = Grid(0, 4, 2, 2, 51.0, -2.0, 50.0, -1.0, 1.0, 1.0, 0)
    return Field(discipline, category, parameter, name, units, when, when, 0,
                 103, 10.0, grid, 0, values, None)


def layered_grib(path: Path) -> GribFile:
    when = datetime(2026, 12, 2, 12, tzinfo=UTC)
    later = when + timedelta(hours=1)
    fields = [
        field((0, 2, 2), "U wind component", "m/s", when, [3, 4, 3, 4]),
        field((0, 2, 3), "V wind component", "m/s", when, [4, 3, 4, 3]),
        field((0, 2, 22), "Wind gust", "m/s", later, [7, 8, 7, 8]),
        field((0, 3, 1), "Mean sea-level pressure", "Pa", when, [101000] * 4),
        field((0, 0, 0), "Temperature", "K", when, [283.15] * 4),
        field((10, 0, 3), "Significant wave height", "m", when, [1.2] * 4),
        field((10, 1, 2), "U current component", "m/s", when, [.2] * 4),
        field((10, 1, 3), "V current component", "m/s", when, [.1] * 4),
    ]
    return GribFile(path, 98, "Fixture", when, fields, [])


class StageFourBTests(unittest.TestCase):
    def test_mean_wind_and_gust_are_independent_at_authoritative_time(self):
        item = layered_grib(Path("fixture.grb2"))
        when = item.reference_time
        wind = item.map_layer(when, layer="wind")
        gust = item.map_layer(when, layer="gust")
        self.assertTrue(wind["available"])
        self.assertEqual(wind["valid_time"], when.isoformat())
        self.assertFalse(gust["available"])
        self.assertEqual(gust["valid_time"], when.isoformat())
        self.assertEqual(gust["reason"], "no_usable_matches")

    def test_supported_layer_catalog_and_canonical_units(self):
        item = layered_grib(Path("fixture.grb2"))
        catalog = item.layer_catalog()
        self.assertEqual(set(catalog), {"wind", "gust", "pressure", "temperature", "waves", "currents"})
        self.assertEqual(catalog["pressure"]["units"], "hPa")
        self.assertEqual(catalog["temperature"]["units"], "°C")
        self.assertEqual(catalog["currents"]["units"], "kn")

    def test_pointer_values_and_fixed_point_meteogram(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            path = Path(tmp) / "fixture.grb2"
            item = layered_grib(path)
            key = str(path.resolve())
            app.files[key] = item
            app.file_meta[key] = {"fingerprint": "fixture", "source_name": path.name,
                                  "batch_id": "fixture", "imported_at": item.reference_time.isoformat()}
            forecast_id = app.file_summary(item, key)["id"]
            data = app.meteogram(forecast_id, 50.5, -1.5)
            self.assertGreaterEqual(len(data["rows"]), 1)
            values = data["rows"][0]["values"]
            self.assertAlmostEqual(values["pressure"]["value"], 1010.0)
            self.assertAlmostEqual(values["temperature"]["value"], 10.0)

    def test_nine_named_presets_are_available(self):
        self.assertEqual(len(MAP_PRESETS), 9)
        self.assertEqual(len({item["id"] for item in MAP_PRESETS}), 9)
        self.assertTrue(all(len(item["bounds"]) == 4 for item in MAP_PRESETS))

    def test_latest_run_selection_keeps_one_run_per_model(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp) / "state")
            base = datetime(2026, 12, 2, 0, tzinfo=UTC)
            for index in range(2):
                path = Path(tmp) / f"run-{index}.grb2"
                item = layered_grib(path)
                item.reference_time = base + timedelta(hours=index * 6)
                key = str(path.resolve())
                app.files[key] = item
                app.file_meta[key] = {"fingerprint": str(index), "batch_id": str(index)}
            app.store.set_setting("latest_run_only", True)
            selected = app._included_files()
            self.assertEqual(len(selected), 1)
            self.assertEqual(selected[0][1].reference_time, base + timedelta(hours=6))

    def test_preferences_survive_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            state = Path(tmp) / "state"
            first = Application(state)
            first.store.set_setting("display_units", "metric")
            first.store.set_setting("display_timezone", "Europe/London")
            second = Application(state)
            self.assertEqual(second.status()["preferences"]["units"], "metric")
            self.assertEqual(second.status()["preferences"]["timezone"], "Europe/London")


if __name__ == "__main__":
    unittest.main()
