"""Permitted public observation connectors and station catalogue.

Every station request is isolated. Successful rows are returned even when a
different station or provider fails, allowing the SQLite cache to remain the
offline source of truth.
"""
from __future__ import annotations

import csv
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone
import json
import re
from typing import Callable, Iterable
import urllib.error
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

from .storage import Observation

MARINE_PROVIDER = "Marine Institute IWBNetwork"
NDBC_PROVIDER = "NOAA NDBC (UK Met Office stations)"
AWC_PROVIDER = "NOAA Aviation Weather Center METAR"
MET_EIREANN_PROVIDER = "Met Éireann current observations"
ERDDAP_BASE = "https://erddap.marine.ie/erddap/tabledap/IWBNetwork.csv"
NDBC_BASE = "https://www.ndbc.noaa.gov/data/realtime2"
AWC_BASE = "https://aviationweather.gov/api/data/metar"
MET_EIREANN_BASE = "https://prodapi.metweb.ie/observations"
DEFAULT_STATIONS = ("M2", "M3", "M5")
DEFAULT_NDBC_STATIONS = ("62103", "62107")
DEFAULT_AWC_STATIONS = ("EGHI", "EGHH", "EICK", "EGJB", "EGJJ", "EGHE")
DEFAULT_MET_EIREANN_STATIONS = ("valentia", "roches-point")
ERROR_EXCERPT_LIMIT = 512
VARIABLES = "station_id,longitude,latitude,time,AtmosphericPressure,WindDirection,WindSpeed,Gust,AirTemperature"
MS_TO_KNOTS = 1.9438444924406


@dataclass(frozen=True, slots=True)
class StationDefinition:
    provider: str
    station_id: str
    station_name: str
    latitude: float
    longitude: float
    variables: tuple[str, ...]
    freshness_minutes: int
    source_url: str
    region: str = "Other"
    station_type: str = "land"
    licence: str = ""

    @property
    def key(self) -> str:
        return station_key(self.provider, self.station_id)

    def public_dict(self) -> dict:
        result = asdict(self)
        result["key"] = self.key
        result["variables"] = list(self.variables)
        return result


STATION_CATALOG = (
    StationDefinition(MARINE_PROVIDER, "M2", "M2", 53.4800, -5.4302,
                      ("wind", "gust", "pressure", "air temperature"), 180, ERDDAP_BASE,
                      "Irish Sea", "offshore buoy"),
    StationDefinition(MARINE_PROVIDER, "M3", "M3", 51.2166, -10.5500,
                      ("wind", "gust", "pressure", "air temperature"), 180, ERDDAP_BASE,
                      "Atlantic approaches", "offshore buoy"),
    StationDefinition(MARINE_PROVIDER, "M5", "M5", 51.6900, -6.7000,
                      ("wind", "gust", "pressure", "air temperature"), 180, ERDDAP_BASE,
                      "Celtic Sea", "offshore buoy"),
    StationDefinition(NDBC_PROVIDER, "62103", "Channel Lightship", 49.9000, -2.9000,
                      ("wind", "gust", "pressure", "air temperature", "water temperature", "waves"),
                      120, f"{NDBC_BASE}/62103.txt", "English Channel", "lightship"),
    StationDefinition(NDBC_PROVIDER, "62107", "Sevenstones Lightship", 50.1020, -6.1000,
                      ("wind", "gust", "pressure", "air temperature", "water temperature", "waves"),
                      120, f"{NDBC_BASE}/62107.txt", "Western approaches", "lightship"),
    StationDefinition(AWC_PROVIDER, "EGHI", "Southampton Airport", 50.9503, -1.3567,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGHI&format=json&hours=48", "Solent", "airport"),
    StationDefinition(AWC_PROVIDER, "EGHH", "Bournemouth Airport", 50.7805, -1.8396,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGHH&format=json&hours=48", "Solent", "airport"),
    StationDefinition(AWC_PROVIDER, "EICK", "Cork Airport", 51.8413, -8.4911,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EICK&format=json&hours=48", "South coast Ireland", "airport"),
    StationDefinition(AWC_PROVIDER, "EGJB", "Guernsey Airport", 49.4347, -2.6019,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGJB&format=json&hours=48", "Channel Islands", "airport"),
    StationDefinition(AWC_PROVIDER, "EGJJ", "Jersey Airport", 49.2079, -2.1955,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGJJ&format=json&hours=48", "Channel Islands", "airport"),
    StationDefinition(AWC_PROVIDER, "EGHE", "St Mary's Airport, Isles of Scilly", 49.9133, -6.2917,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGHE&format=json&hours=48", "Western approaches", "airport"),
    StationDefinition(NDBC_PROVIDER, "62305", "Greenwich Lightship", 50.4000, 0.0000,
                      ("wind", "gust", "pressure", "air temperature", "water temperature", "waves"), 120,
                      f"{NDBC_BASE}/62305.txt", "English Channel", "lightship"),
    StationDefinition(NDBC_PROVIDER, "62304", "Sandettie Lightship", 51.1020, 1.8000,
                      ("wind", "gust", "pressure", "air temperature", "water temperature", "waves"), 120,
                      f"{NDBC_BASE}/62304.txt", "Dover Strait", "lightship"),
    StationDefinition(NDBC_PROVIDER, "62050", "E1", 50.0000, -4.4000,
                      ("wind", "gust", "pressure", "air temperature", "water temperature", "waves"), 120,
                      f"{NDBC_BASE}/62050.txt", "Western Channel", "offshore buoy"),
    StationDefinition(NDBC_PROVIDER, "62163", "Brittany Buoy", 47.5500, -8.4700,
                      ("wind", "gust", "pressure", "air temperature", "water temperature", "waves"), 120,
                      f"{NDBC_BASE}/62163.txt", "Western approaches", "offshore buoy"),
    StationDefinition(AWC_PROVIDER, "EGJA", "Alderney Airport", 49.7060, -2.2150,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGJA&format=json&hours=48", "Channel Islands", "airport"),
    StationDefinition(AWC_PROVIDER, "EGTE", "Exeter Airport", 50.7370, -3.4060,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGTE&format=json&hours=48", "English Channel", "airport"),
    StationDefinition(AWC_PROVIDER, "EGHQ", "Newquay Airport", 50.4380, -4.9980,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGHQ&format=json&hours=48", "Celtic Sea", "airport"),
    StationDefinition(AWC_PROVIDER, "EGDR", "Culdrose", 50.0840, -5.2570,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=EGDR&format=json&hours=48", "Western approaches", "airport"),
    StationDefinition(AWC_PROVIDER, "LFRC", "Cherbourg Airport", 49.6500, -1.4700,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=LFRC&format=json&hours=48", "English Channel", "airport"),
    StationDefinition(AWC_PROVIDER, "LFRB", "Brest Airport", 48.4440, -4.4120,
                      ("wind", "gust", "pressure", "air temperature"), 120,
                      f"{AWC_BASE}?ids=LFRB&format=json&hours=48", "Western approaches", "airport"),
    StationDefinition(MET_EIREANN_PROVIDER, "valentia", "Valentia Observatory", 51.9386, -10.2417,
                      ("wind", "gust", "pressure", "air temperature"), 150,
                      f"{MET_EIREANN_BASE}/valentia/today", "Atlantic approaches", "coastal",
                      "CC BY 4.0; Copyright Met Éireann; modified/cached by Nightjar"),
    StationDefinition(MET_EIREANN_PROVIDER, "roches-point", "Roches Point", 51.7931, -8.2444,
                      ("wind", "gust", "pressure", "air temperature"), 150,
                      f"{MET_EIREANN_BASE}/roches-point/today", "South coast Ireland", "coastal",
                      "CC BY 4.0; Copyright Met Éireann; modified/cached by Nightjar"),
)


def station_key(provider: str, station_id: str) -> str:
    return f"{provider}|{station_id}"


def station_catalog() -> list[dict]:
    return [station.public_dict() for station in STATION_CATALOG]


@dataclass(slots=True)
class StationFetchResult:
    station_id: str
    query_url: str
    http_status: int | None
    observations: list[Observation]
    error: str | None = None
    upstream_error_excerpt: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None and self.http_status is not None and 200 <= self.http_status < 300

    def diagnostic(self) -> dict:
        return {
            "station_id": self.station_id,
            "ok": self.ok,
            "http_status": self.http_status,
            "query_url": self.query_url,
            "row_count": len(self.observations),
            "error": self.error,
            "upstream_error_excerpt": self.upstream_error_excerpt,
        }


@dataclass(slots=True)
class ProviderRefresh:
    provider: str
    stations: list[StationFetchResult]

    @property
    def observations(self) -> list[Observation]:
        return [observation for station in self.stations for observation in station.observations]

    @property
    def outcome(self) -> str:
        if not self.stations:
            return "skipped"
        successful = sum(station.ok for station in self.stations)
        if successful == len(self.stations):
            return "success"
        if successful:
            return "partial"
        return "total_failure"

    def diagnostic(self) -> dict:
        return {
            "provider": self.provider,
            "outcome": self.outcome,
            "successful_stations": [station.station_id for station in self.stations if station.ok],
            "failed_stations": [station.station_id for station in self.stations if not station.ok],
            "received_rows": len(self.observations),
            "stations": [station.diagnostic() for station in self.stations],
        }


class MarineInstituteRefresh(ProviderRefresh):
    def __init__(self, stations: list[StationFetchResult]):
        super().__init__(MARINE_PROVIDER, stations)


class NDBCRefresh(ProviderRefresh):
    def __init__(self, stations: list[StationFetchResult]):
        super().__init__(NDBC_PROVIDER, stations)


class AviationWeatherRefresh(ProviderRefresh):
    def __init__(self, stations: list[StationFetchResult]):
        super().__init__(AWC_PROVIDER, stations)


class MetEireannRefresh(ProviderRefresh):
    def __init__(self, stations: list[StationFetchResult]):
        super().__init__(MET_EIREANN_PROVIDER, stations)


@dataclass(slots=True)
class ObservationRefresh:
    providers: list[ProviderRefresh]

    @property
    def station_results(self) -> list[tuple[str, StationFetchResult]]:
        return [(provider.provider, station) for provider in self.providers for station in provider.stations]

    @property
    def observations(self) -> list[Observation]:
        return [observation for provider in self.providers for observation in provider.observations]

    @property
    def outcome(self) -> str:
        results = self.station_results
        if not results:
            return "skipped"
        successful = sum(result.ok for _, result in results)
        if successful == len(results):
            return "success"
        if successful:
            return "partial"
        return "total_failure"

    def diagnostic(self) -> dict:
        successful = [station_key(provider, result.station_id)
                      for provider, result in self.station_results if result.ok]
        failed = [station_key(provider, result.station_id)
                  for provider, result in self.station_results if not result.ok]
        return {
            "outcome": self.outcome,
            "successful_stations": successful,
            "failed_stations": failed,
            "received_rows": len(self.observations),
            "providers": [provider.diagnostic() for provider in self.providers],
        }


def _number(row: dict, key: str) -> float | None:
    value = str(row.get(key) or "").strip()
    if not value or value.upper() == "MM":
        return None
    try:
        result = float(value)
    except ValueError:
        return None
    return None if abs(result) >= 9999 else result


def parse_erddap_csv(text: str) -> list[Observation]:
    lines = text.splitlines()
    if len(lines) < 3:
        return []
    reader = csv.DictReader([lines[0], *lines[2:]])
    results: list[Observation] = []
    for row in reader:
        station = (row.get("station_id") or "").strip()
        when = (row.get("time") or "").strip()
        lat, lon = _number(row, "latitude"), _number(row, "longitude")
        if not station or not when or lat is None or lon is None:
            continue
        results.append(Observation(
            provider=MARINE_PROVIDER, station_id=station, station_name=station,
            observed_at=when, latitude=lat, longitude=lon,
            wind_speed_kn=_number(row, "WindSpeed"),
            wind_direction_deg=_number(row, "WindDirection"),
            gust_kn=_number(row, "Gust"), pressure_hpa=_number(row, "AtmosphericPressure"),
            air_temp_c=_number(row, "AirTemperature"), quality="provider-real-time",
        ))
    return results


def parse_ndbc_text(text: str, station: StationDefinition,
                    earliest: datetime | None = None) -> list[Observation]:
    """Parse NDBC realtime2 standard meteorological text into canonical units."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if len(lines) < 3:
        return []
    header = lines[0].lstrip("#").split()
    results: list[Observation] = []
    for line in lines[2:]:
        values = line.split()
        if len(values) < len(header):
            continue
        row = dict(zip(header, values))
        try:
            when = datetime(int(row["YY"]), int(row["MM"]), int(row["DD"]),
                            int(row["hh"]), int(row.get("mm", 0)), tzinfo=timezone.utc)
        except (KeyError, TypeError, ValueError):
            continue
        if earliest and when < earliest:
            continue
        wind_ms, gust_ms = _number(row, "WSPD"), _number(row, "GST")
        results.append(Observation(
            provider=NDBC_PROVIDER, station_id=station.station_id,
            station_name=station.station_name, observed_at=when.isoformat().replace("+00:00", "Z"),
            latitude=station.latitude, longitude=station.longitude,
            wind_speed_kn=None if wind_ms is None else wind_ms * MS_TO_KNOTS,
            wind_direction_deg=_number(row, "WDIR"),
            gust_kn=None if gust_ms is None else gust_ms * MS_TO_KNOTS,
            pressure_hpa=_number(row, "PRES"), air_temp_c=_number(row, "ATMP"),
            water_temp_c=_number(row, "WTMP"), wave_height_m=_number(row, "WVHT"),
            wave_period_s=_number(row, "DPD") or _number(row, "APD"),
            quality="provider-real-time",
        ))
    return results


def _awc_time(value) -> str | None:
    if isinstance(value, (int, float)):
        return datetime.fromtimestamp(value, timezone.utc).isoformat().replace("+00:00", "Z")
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(str(value).strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


def parse_awc_json(text: str, station: StationDefinition,
                   earliest: datetime | None = None) -> list[Observation]:
    """Parse the documented AviationWeather.gov METAR JSON response.

    METAR wind speed and gust are already in knots; altimeter/sea-level pressure
    are hPa and temperature is degrees Celsius.
    """
    payload = json.loads(text)
    if not isinstance(payload, list):
        return []
    results: list[Observation] = []
    for row in payload:
        if not isinstance(row, dict) or str(row.get("icaoId") or "").upper() != station.station_id:
            continue
        observed_at = _awc_time(row.get("obsTime") or row.get("reportTime"))
        if not observed_at:
            continue
        observed = datetime.fromisoformat(observed_at.replace("Z", "+00:00"))
        if earliest and observed < earliest:
            continue
        latitude = _number(row, "lat")
        longitude = _number(row, "lon")
        results.append(Observation(
            provider=AWC_PROVIDER, station_id=station.station_id,
            station_name=station.station_name, observed_at=observed_at,
            latitude=station.latitude if latitude is None else latitude,
            longitude=station.longitude if longitude is None else longitude,
            wind_speed_kn=_number(row, "wspd"), wind_direction_deg=_number(row, "wdir"),
            gust_kn=_number(row, "wgst"),
            pressure_hpa=_number(row, "slp") or _number(row, "altim"),
            air_temp_c=_number(row, "temp"), quality="provider-real-time",
        ))
    return results


def parse_met_eireann_json(text: str, station: StationDefinition,
                           earliest: datetime | None = None) -> list[Observation]:
    """Normalise Met Éireann's licensed hourly ``today`` observation JSON.

    The source publishes local Irish civil time.  Nightjar converts it to UTC,
    keeps the source's not-quality-controlled status visible, and caches the
    normalised rows under the provider/station/time primary key.
    """
    payload = json.loads(text)
    if not isinstance(payload, list):
        return []
    dublin = ZoneInfo("Europe/Dublin")
    results: list[Observation] = []
    for row in payload:
        if not isinstance(row, dict):
            continue
        try:
            local = datetime.strptime(
                f"{str(row.get('date') or '').strip()} {str(row.get('reportTime') or '').strip()}",
                "%d-%m-%Y %H:%M",
            ).replace(tzinfo=dublin)
        except ValueError:
            continue
        observed = local.astimezone(timezone.utc)
        if earliest and observed < earliest:
            continue
        speed = _number(row, "windSpeed")
        direction = _number(row, "windDirection")
        if speed is None or speed <= 0 or not str(row.get("cardinalWindDirection") or "").strip():
            direction = None
        results.append(Observation(
            provider=MET_EIREANN_PROVIDER, station_id=station.station_id,
            station_name=station.station_name,
            observed_at=observed.isoformat().replace("+00:00", "Z"),
            latitude=station.latitude, longitude=station.longitude,
            wind_speed_kn=speed, wind_direction_deg=direction,
            gust_kn=_number(row, "windGust"), pressure_hpa=_number(row, "pressure"),
            air_temp_c=_number(row, "temperature"), quality="provider-not-quality-controlled",
        ))
    return results


def build_erddap_url(station: str, start: datetime, end: datetime) -> str:
    start_text = start.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    end_text = end.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")
    query = f'{VARIABLES}&station_id="{station}"&time>={start_text}&time<={end_text}'
    return ERDDAP_BASE + "?" + urllib.parse.quote(query, safe=",=&:-")


def build_ndbc_url(station: str) -> str:
    return f"{NDBC_BASE}/{urllib.parse.quote(station, safe='')}.txt"


def build_awc_url(station: str, hours: int = 48) -> str:
    query = urllib.parse.urlencode({"ids": station, "format": "json", "hours": max(1, min(48, int(hours)))})
    return f"{AWC_BASE}?{query}"


def _excerpt(data: bytes | str | None) -> str | None:
    if not data:
        return None
    text = data.decode("utf-8", "replace") if isinstance(data, bytes) else data
    text = re.sub(r"\s+", " ", text).strip()
    return text[:ERROR_EXCERPT_LIMIT] or None


def _response_status(response) -> int | None:
    status = getattr(response, "status", None)
    if status is None and hasattr(response, "getcode"):
        status = response.getcode()
    return int(status) if status is not None else None


def _request_text(url: str, opener: Callable, timeout: int) -> tuple[int | None, bytes]:
    request = urllib.request.Request(url, headers={"User-Agent": "NightjarWeather/0.4.1 (local sailing application)"})
    with opener(request, timeout=timeout) as response:
        return _response_status(response), response.read()


def _failure(station: str, url: str, exc: Exception) -> StationFetchResult:
    if isinstance(exc, urllib.error.HTTPError):
        try:
            body = exc.read()
        except Exception:
            body = b""
        reason = str(exc.reason).strip() if exc.reason else "request rejected"
        return StationFetchResult(station, url, int(exc.code), [], f"HTTP {exc.code}: {reason}", _excerpt(body))
    if isinstance(exc, urllib.error.URLError):
        return StationFetchResult(station, url, None, [], f"Network error: {exc.reason}")
    return StationFetchResult(station, url, None, [], f"{type(exc).__name__}: {exc}")


def fetch_marine_institute(stations: Iterable[str] = DEFAULT_STATIONS, hours: int = 48,
                           timeout: int = 25, *, opener: Callable = urllib.request.urlopen,
                           now: datetime | None = None) -> MarineInstituteRefresh:
    end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    start = end - timedelta(hours=hours)
    results: list[StationFetchResult] = []
    for station in stations:
        url = build_erddap_url(station, start, end)
        try:
            status, body = _request_text(url, opener, timeout)
            if status is None or not 200 <= status < 300:
                results.append(StationFetchResult(station, url, status, [],
                                                  f"Unexpected HTTP status {status}", _excerpt(body)))
                continue
            observations = parse_erddap_csv(body.decode("utf-8-sig"))
            if not observations:
                results.append(StationFetchResult(station, url, status, [],
                                                  "No valid rows returned", _excerpt(body)))
            else:
                results.append(StationFetchResult(station, url, status, observations))
        except Exception as exc:
            results.append(_failure(station, url, exc))
    return MarineInstituteRefresh(results)


def fetch_ndbc(stations: Iterable[str] = DEFAULT_NDBC_STATIONS, hours: int = 48,
               timeout: int = 25, *, opener: Callable = urllib.request.urlopen,
               now: datetime | None = None) -> NDBCRefresh:
    end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    earliest = end - timedelta(hours=hours)
    definitions = {station.station_id: station for station in STATION_CATALOG if station.provider == NDBC_PROVIDER}
    results: list[StationFetchResult] = []
    for station_id in stations:
        url = build_ndbc_url(station_id)
        definition = definitions.get(station_id)
        if definition is None:
            results.append(StationFetchResult(station_id, url, None, [], "Unknown NDBC station"))
            continue
        try:
            status, body = _request_text(url, opener, timeout)
            if status is None or not 200 <= status < 300:
                results.append(StationFetchResult(station_id, url, status, [],
                                                  f"Unexpected HTTP status {status}", _excerpt(body)))
                continue
            observations = parse_ndbc_text(body.decode("utf-8-sig"), definition, earliest)
            if not observations:
                results.append(StationFetchResult(station_id, url, status, [],
                                                  "No valid recent rows returned", _excerpt(body)))
            else:
                results.append(StationFetchResult(station_id, url, status, observations))
        except Exception as exc:
            results.append(_failure(station_id, url, exc))
    return NDBCRefresh(results)


def fetch_aviation_weather(stations: Iterable[str] = DEFAULT_AWC_STATIONS, hours: int = 48,
                           timeout: int = 25, *, opener: Callable = urllib.request.urlopen,
                           now: datetime | None = None) -> AviationWeatherRefresh:
    end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    earliest = end - timedelta(hours=hours)
    definitions = {station.station_id: station for station in STATION_CATALOG
                   if station.provider == AWC_PROVIDER}

    def fetch(station_id: str) -> StationFetchResult:
        url = build_awc_url(station_id, hours)
        definition = definitions.get(station_id)
        if definition is None:
            return StationFetchResult(station_id, url, None, [], "Unknown METAR station")
        try:
            status, body = _request_text(url, opener, timeout)
            if status is None or not 200 <= status < 300:
                return StationFetchResult(station_id, url, status, [],
                                          f"Unexpected HTTP status {status}", _excerpt(body))
            observations = parse_awc_json(body.decode("utf-8-sig"), definition, earliest)
            if not observations:
                return StationFetchResult(station_id, url, status, [],
                                          "No valid recent METAR rows returned", _excerpt(body))
            return StationFetchResult(station_id, url, status, observations)
        except Exception as exc:
            return _failure(station_id, url, exc)

    # Each request takes seconds, so a few run together; results keep their order.
    with ThreadPoolExecutor(max_workers=4) as pool:
        return AviationWeatherRefresh(list(pool.map(fetch, stations)))


def fetch_met_eireann(stations: Iterable[str] = DEFAULT_MET_EIREANN_STATIONS, hours: int = 48,
                      timeout: int = 25, *, opener: Callable = urllib.request.urlopen,
                      now: datetime | None = None) -> MetEireannRefresh:
    end = (now or datetime.now(timezone.utc)).astimezone(timezone.utc).replace(microsecond=0)
    earliest = end - timedelta(hours=hours)
    definitions = {station.station_id: station for station in STATION_CATALOG
                   if station.provider == MET_EIREANN_PROVIDER}
    results: list[StationFetchResult] = []
    for station_id in stations:
        definition = definitions.get(station_id)
        url = f"{MET_EIREANN_BASE}/{urllib.parse.quote(station_id, safe='')}/today"
        if definition is None:
            results.append(StationFetchResult(station_id, url, None, [], "Unknown Met Éireann station"))
            continue
        try:
            status, body = _request_text(url, opener, timeout)
            if status is None or not 200 <= status < 300:
                results.append(StationFetchResult(station_id, url, status, [],
                                                  f"Unexpected HTTP status {status}", _excerpt(body)))
                continue
            observations = parse_met_eireann_json(body.decode("utf-8-sig"), definition, earliest)
            if not observations:
                results.append(StationFetchResult(station_id, url, status, [],
                                                  "No valid recent rows returned", _excerpt(body)))
            else:
                results.append(StationFetchResult(station_id, url, status, observations))
        except Exception as exc:
            results.append(_failure(station_id, url, exc))
    return MetEireannRefresh(results)


def fetch_observations(enabled_keys: Iterable[str] | None = None, *, hours: int = 48,
                       timeout: int = 25, opener: Callable = urllib.request.urlopen,
                       now: datetime | None = None) -> ObservationRefresh:
    enabled = set(enabled_keys) if enabled_keys is not None else {station.key for station in STATION_CATALOG}
    marine = [station.station_id for station in STATION_CATALOG
              if station.provider == MARINE_PROVIDER and station.key in enabled]
    ndbc = [station.station_id for station in STATION_CATALOG
            if station.provider == NDBC_PROVIDER and station.key in enabled]
    awc = [station.station_id for station in STATION_CATALOG
           if station.provider == AWC_PROVIDER and station.key in enabled]
    met_eireann = [station.station_id for station in STATION_CATALOG
                   if station.provider == MET_EIREANN_PROVIDER and station.key in enabled]
    return ObservationRefresh([
        fetch_marine_institute(marine, hours, timeout, opener=opener, now=now),
        fetch_ndbc(ndbc, hours, timeout, opener=opener, now=now),
        fetch_aviation_weather(awc, hours, timeout, opener=opener, now=now),
        fetch_met_eireann(met_eireann, hours, timeout, opener=opener, now=now),
    ])
