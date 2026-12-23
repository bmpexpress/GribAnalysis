from support import TemporaryDirectory
import unittest
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
import urllib.error
import urllib.parse

from nightjar_weather.providers import (
    ERROR_EXCERPT_LIMIT,
    MarineInstituteRefresh,
    ObservationRefresh,
    StationFetchResult,
    build_erddap_url,
    fetch_marine_institute,
    parse_erddap_csv,
)
from nightjar_weather.server import Application
from nightjar_weather.storage import Observation

SAMPLE = """station_id,longitude,latitude,time,AtmosphericPressure,WindDirection,WindSpeed,Gust,AirTemperature
,deg_east,deg_north,UTC,mbar,degrees_true,knots,knots,degree_C
M2,-5.4302,53.48,2026-12-01T20:00:00Z,1012.4,245,18.2,23.1,14.5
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


class ProviderTests(unittest.TestCase):
    def test_erddap_units_row_is_skipped(self):
        rows = parse_erddap_csv(SAMPLE)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0].station_id, "M2")
        self.assertEqual(rows[0].wind_speed_kn, 18.2)
        self.assertEqual(rows[0].pressure_hpa, 1012.4)

    def test_erddap_url_encodes_quotes_and_comparison_operators(self):
        start = datetime(2026, 11, 29, 20, 0, tzinfo=timezone.utc)
        end = datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc)
        url = build_erddap_url("M2", start, end)

        self.assertIn("station_id=%22M2%22", url)
        self.assertIn("time%3E=2026-11-29T20:00:00Z", url)
        self.assertIn("time%3C=2026-12-01T20:00:00Z", url)
        self.assertNotIn('station_id="M2"', url)
        self.assertNotIn("time>=", url)
        self.assertNotIn("time<=", url)

    def test_partial_failure_keeps_fetching_other_stations(self):
        calls = []

        def opener(request, timeout):
            calls.append(request.full_url)
            station = urllib.parse.unquote(request.full_url).split('station_id="', 1)[1].split('"', 1)[0]
            if station == "M3":
                body = ("upstream rejected query " + "x" * 800).encode()
                raise urllib.error.HTTPError(request.full_url, 400, "Bad Request", {}, BytesIO(body))
            return FakeResponse(SAMPLE.replace("M2,", f"{station},"))

        refresh = fetch_marine_institute(
            ("M2", "M3", "M5"), opener=opener,
            now=datetime(2026, 12, 1, 20, 0, tzinfo=timezone.utc),
        )

        self.assertEqual(len(calls), 3)
        self.assertEqual(refresh.outcome, "partial")
        self.assertEqual([row.station_id for row in refresh.observations], ["M2", "M5"])
        diagnostics = refresh.diagnostic()
        self.assertEqual(diagnostics["successful_stations"], ["M2", "M5"])
        self.assertEqual(diagnostics["failed_stations"], ["M3"])
        m3 = diagnostics["stations"][1]
        self.assertEqual(m3["http_status"], 400)
        self.assertIn("station_id=%22M3%22", m3["query_url"])
        self.assertLessEqual(len(m3["upstream_error_excerpt"]), ERROR_EXCERPT_LIMIT)

    def test_total_failure_preserves_cached_observations(self):
        with TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            cached = Observation(
                "Marine Institute IWBNetwork", "M3", "M3", "2026-12-01T19:00:00Z",
                51.2166, -10.55, wind_speed_kn=12.0,
            )
            app.store.add_observations([cached])
            failed = MarineInstituteRefresh([
                StationFetchResult(station, f"https://example.invalid/{station}", None, [], "Network error: offline")
                for station in ("M2", "M3", "M5")
            ])

            with patch("nightjar_weather.server.fetch_observations", return_value=ObservationRefresh([failed])):
                result = app.refresh_observations()

            self.assertEqual(result["outcome"], "total_failure")
            self.assertEqual(result["stored"], 0)
            self.assertEqual(app.store.stations()[0]["station_id"], "M3")
            self.assertEqual(app.store.stations()[0]["wind_speed_kn"], 12.0)
            self.assertEqual(app.refresh_status, "total_failure")
            app.store.connection.close()

    def test_partial_refresh_updates_available_stations_and_retains_failed_station_cache(self):
        with TemporaryDirectory() as tmp:
            app = Application(Path(tmp))
            app.store.add_observations([Observation(
                "Marine Institute IWBNetwork", "M3", "M3", "2026-12-01T18:00:00Z",
                51.2166, -10.55, wind_speed_kn=9.0,
            )])
            m2 = parse_erddap_csv(SAMPLE)[0]
            m5 = parse_erddap_csv(SAMPLE.replace("M2,", "M5,"))[0]
            partial = MarineInstituteRefresh([
                StationFetchResult("M2", "https://example.invalid/M2", 200, [m2]),
                StationFetchResult("M3", "https://example.invalid/M3", 503, [], "HTTP 503: unavailable"),
                StationFetchResult("M5", "https://example.invalid/M5", 200, [m5]),
            ])

            with patch("nightjar_weather.server.fetch_observations", return_value=ObservationRefresh([partial])):
                result = app.refresh_observations()

            stations = {row["station_id"]: row for row in app.store.stations()}
            self.assertEqual(result["outcome"], "partial")
            self.assertEqual(result["stored"], 2)
            self.assertEqual(set(stations), {"M2", "M3", "M5"})
            self.assertEqual(stations["M3"]["wind_speed_kn"], 9.0)
            self.assertEqual(app.refresh_status, "partial")
            app.store.connection.close()


if __name__ == "__main__":
    unittest.main()
