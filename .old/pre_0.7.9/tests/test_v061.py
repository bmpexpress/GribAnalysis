from support import TemporaryDirectory
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from nightjar_weather.grib2 import GribError, inspect_file
from nightjar_weather.live_expedition import parse_live_line, observation_from_state
from nightjar_weather.server import Application
from nightjar_weather.storage import Observation
from test_stage3 import FakeForecast


class V061Tests(unittest.TestCase):
    def test_expedition_tcp_nmea_is_read_only_and_builds_boat_observation(self):
        state = {}
        self.assertTrue(parse_live_line("$GPRMC,120000,A,5030.000,N,00120.000,W,6.2,090.0,041226,,,A", state))
        self.assertTrue(parse_live_line("$WIMWD,240.0,T,0.0,M,12.0,N,6.2,M", state))
        # Expedition's wind is relative to the water, so it is not used without the current.
        self.assertIsNone(observation_from_state(state))
        state.update(set=60, drift=2)
        observation = observation_from_state(state, datetime(2026, 12, 4, 12, tzinfo=timezone.utc))
        self.assertIsNotNone(observation)
        self.assertEqual(observation.station_id, "EXPEDITION_BOAT")
        self.assertAlmostEqual(observation.latitude, 50.5)
        self.assertAlmostEqual(observation.longitude, -1.333333, places=5)
        self.assertAlmostEqual(observation.wind_speed_kn, 14.0)
        self.assertAlmostEqual(observation.wind_direction_deg, 240.0)

    def test_overlap_ranking_uses_only_shared_observation_times(self):
        with TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
            times = [now - timedelta(hours=2), now - timedelta(hours=1)]
            app.store.add_observations([
                Observation("fixture", "TEST", "Test", when.isoformat(), 50.0, -3.0,
                            wind_speed_kn=10.0, wind_direction_deg=250.0)
                for when in times
            ])
            first = FakeForecast(Path(tmp) / "first.grb", times, speed=11.0)
            first.model = "First"
            second = FakeForecast(Path(tmp) / "second.grb", [times[1]], speed=13.0)
            second.model = "Second"
            app.files[str(first.path)] = first
            app.files[str(second.path)] = second
            result = app.comparison("TEST", 3, now=now, mae_limit_kn=5, maae_limit_deg=45)
            models = {item["model"]: item for item in result["evidence"]["models"]}
            self.assertEqual(result["evidence"]["ranking"]["common_sample_count"], 1)
            self.assertEqual(models["First"]["ranking_sample_count"], 1)
            self.assertEqual(models["Second"]["ranking_sample_count"], 1)
            self.assertLess(models["First"]["rank"], models["Second"]["rank"])

    def test_encrypted_expedition_ukv_is_identified_with_actionable_message(self):
        with TemporaryDirectory() as tmp:
            sample = Path(tmp) / "EX_UM_UKV.gre.txt"
            sample.write_bytes(b"grbenc01" + bytes(range(32)))
            with self.assertRaisesRegex(GribError, "encrypted GRIB package"):
                inspect_file(sample)


if __name__ == "__main__":
    unittest.main()