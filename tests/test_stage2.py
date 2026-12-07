import sqlite3
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from nightjar_weather.providers import (
    MARINE_PROVIDER,
    NDBC_PROVIDER,
    NDBCRefresh,
    ObservationRefresh,
    STATION_CATALOG,
    StationFetchResult,
    fetch_ndbc,
    parse_ndbc_text,
    station_key,
)
from nightjar_weather.server import Application
from nightjar_weather.storage import Observation, Store

NDBC_SAMPLE = """#YY  MM DD hh mm WDIR WSPD GST WVHT DPD APD MWD PRES ATMP WTMP DEWP VIS PTDY TIDE
#yr  mo dy hr mn degT m/s  m/s m sec sec degT hPa degC degC degC nmi hPa ft
2026 12 01 20 00 250 8.2 11.0 1.7 7.0 6.2 240 1016.0 13.6 14.0 10.0 MM MM MM
2026 12 01 19 00 MM MM MM 1.5 6.0 5.8 235 1015.5 13.4 14.0 MM MM MM MM
"""


class FakeResponse:
    def __init__(self, body: str, status: int = 200):
        self.body = body.encode()
        self.status = status

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def read(self):
        return self.body


class StageTwoTests(unittest.TestCase):
    def test_ndbc_parser_converts_units_and_keeps_wave_fields(self):
        definition = next(item for item in STATION_CATALOG if item.station_id == "62103")
        rows = parse_ndbc_text(NDBC_SAMPLE, definition)
        self.assertEqual(len(rows), 2)
        self.assertAlmostEqual(rows[0].wind_speed_kn, 15.94, places=2)
        self.assertAlmostEqual(rows[0].gust_kn, 21.38, places=2)
        self.assertEqual(rows[0].wave_height_m, 1.7)
        self.assertEqual(rows[0].wave_period_s, 7.0)
        self.assertEqual(rows[0].pressure_hpa, 1016.0)
        self.assertIsNone(rows[1].wind_speed_kn)

    def test_ndbc_malformed_station_does_not_discard_other_station(self):
        def opener(request, timeout):
            return FakeResponse("not a valid NDBC response" if "62107" in request.full_url else NDBC_SAMPLE)

        refresh = fetch_ndbc(("62103", "62107"), opener=opener,
                             now=datetime(2026, 12, 1, 21, tzinfo=timezone.utc))
        self.assertEqual(refresh.outcome, "partial")
        self.assertEqual(len(refresh.observations), 2)
        self.assertEqual(refresh.stations[1].error, "No valid recent rows returned")

    def test_old_database_migrates_without_losing_cached_history(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "old.db"
            connection = sqlite3.connect(path)
            connection.execute("""CREATE TABLE observations (
                provider TEXT NOT NULL, station_id TEXT NOT NULL, station_name TEXT NOT NULL,
                observed_at TEXT NOT NULL, latitude REAL NOT NULL, longitude REAL NOT NULL,
                wind_speed_kn REAL, wind_direction_deg REAL, gust_kn REAL,
                pressure_hpa REAL, air_temp_c REAL, quality TEXT NOT NULL,
                PRIMARY KEY(provider, station_id, observed_at))""")
            connection.execute("INSERT INTO observations VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
                               (MARINE_PROVIDER, "M2", "M2", "2026-12-01T20:00:00Z",
                                53.48, -5.43, 10.0, 250.0, 12.0, 1015.0, 13.0, "provider-real-time"))
            connection.commit(); connection.close()
            store = Store(path)
            self.assertEqual(store.station(MARINE_PROVIDER, "M2")["wind_speed_kn"], 10.0)
            columns = {row[1] for row in store.connection.execute("PRAGMA table_info(observations)")}
            self.assertTrue({"wave_height_m", "wave_period_s", "water_temp_c"}.issubset(columns))

    def test_disable_retains_history_and_excludes_station_from_refresh(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            now = datetime.now(timezone.utc).replace(microsecond=0)
            cached = Observation(NDBC_PROVIDER, "62103", "Channel Lightship",
                                 now.isoformat().replace("+00:00", "Z"), 49.9, -2.9,
                                 wind_speed_kn=12.0, wave_height_m=1.2,
                                 quality="provider-real-time")
            app.store.add_observations([cached])
            key = station_key(NDBC_PROVIDER, "62103")
            app.store.set_setting("disabled_stations", [key])
            captured = {}

            def fake_fetch(enabled):
                captured["enabled"] = enabled
                return ObservationRefresh([NDBCRefresh([])])

            with patch("nightjar_weather.server.fetch_observations", side_effect=fake_fetch):
                result = app.refresh_observations()
            self.assertNotIn(key, captured["enabled"])
            self.assertEqual(result["outcome"], "skipped")
            self.assertEqual(app.store.station(NDBC_PROVIDER, "62103")["wind_speed_kn"], 12.0)
            managed = next(item for item in app.station_management() if item["key"] == key)
            self.assertEqual(managed["status"], "disabled")
            self.assertIn("cache", managed["exclusion_reason"].lower())

    def test_source_freshness_marks_stale_without_deleting_data(self):
        with tempfile.TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            old = datetime.now(timezone.utc) - timedelta(hours=5)
            app.store.add_observations([Observation(
                NDBC_PROVIDER, "62103", "Channel Lightship",
                old.isoformat().replace("+00:00", "Z"), 49.9, -2.9,
                pressure_hpa=1012.0, quality="provider-real-time")])
            managed = next(item for item in app.station_management() if item["station_id"] == "62103")
            self.assertEqual(managed["status"], "stale")
            self.assertIn("120 minute", managed["exclusion_reason"])


if __name__ == "__main__":
    unittest.main()
