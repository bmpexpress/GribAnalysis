import json
import shutil
import subprocess
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace

from nightjar_weather.providers import NDBC_PROVIDER, STATION_CATALOG
from nightjar_weather.server import Application
from nightjar_weather.storage import Observation


class FakeForecast:
    def __init__(self, path: Path, valid_times, speed=12.0):
        self.path = path
        self.model = "FixtureModel"
        self.reference_time = min(valid_times) - timedelta(hours=1)
        self.extent = (-4.0, 49.0, -2.0, 51.0)
        self.fields = []
        for when in valid_times:
            self.fields.extend([
                SimpleNamespace(valid_time=when, discipline=0, category=2, parameter=2, values=[1.0]),
                SimpleNamespace(valid_time=when, discipline=0, category=2, parameter=3, values=[1.0]),
            ])
        self._speed = speed

    def wind_at(self, lat, lon, when):
        valid = min((field.valid_time for field in self.fields), key=lambda value: abs(value - when))
        return {"valid_time": valid.isoformat(), "speed_kn": self._speed,
                "direction_deg": 250, "u_ms": 1.0, "v_ms": 1.0}


class StageThreeTests(unittest.TestCase):
    def test_configured_62107_identity_is_sevenstones_not_seven_sisters(self):
        station = next(item for item in STATION_CATALOG if item.station_id == "62107")
        self.assertEqual(station.station_name, "Sevenstones Lightship")
        self.assertNotIn("sisters", station.station_name.lower())

    def test_evidence_layer_uses_actual_times_and_scores_common_samples(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            now = datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc)
            times = [now - timedelta(hours=2), now - timedelta(hours=1)]
            app.store.add_observations([
                Observation(NDBC_PROVIDER, "62103", "Channel Lightship",
                            times[0].isoformat(), 49.9, -2.9, wind_speed_kn=10.0,
                            quality="provider-real-time"),
                Observation(NDBC_PROVIDER, "62103", "Channel Lightship",
                            times[1].isoformat(), 49.9, -2.9, wind_speed_kn=14.0,
                            quality="provider-real-time"),
                Observation(NDBC_PROVIDER, "62103", "Channel Lightship",
                            (now - timedelta(minutes=30)).isoformat(), 49.9, -2.9,
                            wind_speed_kn=None, quality="provider-real-time"),
            ])
            forecast = FakeForecast(Path(tmp) / "fixture.grb", times)
            app.files[str(forecast.path)] = forecast
            result = app.comparison("62103", 3, now=now)
            self.assertEqual(result["display_timezone"], "UTC")
            self.assertEqual(result["window_start"], (now - timedelta(hours=3)).isoformat())
            self.assertEqual([row["observed_at"] for row in result["observations"]],
                             [item.isoformat() for item in times] + [(now - timedelta(minutes=30)).isoformat()])
            summary = result["evidence"]["models"][0]
            self.assertEqual(summary["sample_count"], 2)
            self.assertEqual(summary["eligible_observations"], 2)
            self.assertEqual(summary["coverage_percent"], 100.0)
            self.assertEqual(summary["mean_bias_kn"], 0.0)
            self.assertEqual(summary["mae_kn"], 2.0)
            self.assertEqual(result["evidence"]["score_status"], "enabled")
            self.assertEqual(summary["agreement_score"], 60.0)
            self.assertEqual(summary["rank"], 1)
            self.assertEqual(result["evidence"]["ranking"]["common_sample_count"], 2)

    def test_selected_window_changes_returned_observations(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            now = datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc)
            app.store.add_observations([
                Observation(NDBC_PROVIDER, "62103", "Channel Lightship",
                            (now - timedelta(hours=2)).isoformat(), 49.9, -2.9,
                            wind_speed_kn=10.0, quality="provider-real-time"),
                Observation(NDBC_PROVIDER, "62103", "Channel Lightship",
                            (now - timedelta(hours=5)).isoformat(), 49.9, -2.9,
                            wind_speed_kn=11.0, quality="provider-real-time"),
            ])
            self.assertEqual(len(app.comparison("62103", 3, now=now)["observations"]), 1)
            self.assertEqual(len(app.comparison("62103", 6, now=now)["observations"]), 2)

    def test_external_basemap_is_scanned_in_place_with_explicit_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            nested = root / "Solent"
            nested.mkdir()
            image = nested / "chart.png"
            image.write_bytes(b"not copied; browser validates the actual image")
            app = Application(root / "state")
            result = app.configure_basemap({"folder": str(root), "selected": "Solent/chart.png",
                                            "bounds": [-2.0, 49.0, 1.0, 52.0], "enabled": True})
            self.assertEqual(result["files"], ["Solent/chart.png"])
            self.assertTrue(result["enabled"])
            self.assertEqual(app.basemap_path("Solent/chart.png"), image.resolve())
            self.assertFalse((root / "state" / "chart.png").exists())
            with self.assertRaises(ValueError):
                app.basemap_path("../chart.png")

    @unittest.skipUnless(shutil.which("node"), "Node is optional; browser app has no Node runtime dependency")
    def test_axis_ticks_adapt_to_window_and_width_and_use_utc_labels(self):
        module = Path(__file__).parents[1] / "src/nightjar_weather/web/chart_axis.js"
        script = f"""
const axis=require({json.dumps(str(module))});
const start=Date.parse('2026-12-01T16:00:00Z');
const end=Date.parse('2026-12-01T22:00:00Z');
const narrow=axis.buildTicks(start,end,360);
const wide=axis.buildTicks(start,end,1000);
if (!(wide.ticks.length >= narrow.ticks.length)) process.exit(2);
if (!(wide.step <= narrow.step)) process.exit(3);
const label=axis.formatTick(Date.parse('2026-12-01T18:00:00Z'),end-start,null);
if (!label.includes('18:00')) process.exit(4);
console.log(JSON.stringify({{narrow:narrow.ticks.length,wide:wide.ticks.length,label}}));
"""
        completed = subprocess.run(["node", "-e", script], check=True, text=True,
                                   capture_output=True)
        result = json.loads(completed.stdout)
        self.assertGreaterEqual(result["wide"], result["narrow"])
        self.assertIn("18:00", result["label"])


if __name__ == "__main__":
    unittest.main()
