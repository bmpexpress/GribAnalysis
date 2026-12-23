from support import TemporaryDirectory
import unittest
from datetime import datetime, timezone
from pathlib import Path
from nightjar_weather.storage import Observation, Store


class StoreTests(unittest.TestCase):
    def test_observation_upsert_and_latest_station(self):
        with TemporaryDirectory() as tmp:
            store = Store(Path(tmp) / "test.db")
            item = Observation("test", "A", "Alpha", datetime.now(timezone.utc).isoformat(), 50.0, -1.0, wind_speed_kn=10)
            store.add_observations([item]); item.wind_speed_kn = 11; store.add_observations([item])
            self.assertEqual(len(store.stations()), 1)
            self.assertEqual(store.stations()[0]["wind_speed_kn"], 11)
