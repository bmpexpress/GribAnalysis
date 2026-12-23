"""On-request download of the Met Office UKV model from its public archive.

Source: Met Office UK deterministic 2 km data on AWS Open Data (NetCDF, licence
CC BY-SA 4.0). Files are read in memory; only the analysis area, resampled to a
regular latitude/longitude grid, is passed on. Nothing is requested until the user
asks for a download.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
import io
import math
from pathlib import Path
import time
import urllib.error
import urllib.parse
import urllib.request

from .grib2 import Field, Grid, GribError, GribFile, LazyValues, np

BUCKET = "https://met-office-atmospheric-model-data.s3.eu-west-2.amazonaws.com/"
PREFIX = "uk-deterministic-2km/"
ATTRIBUTION = "Met Office UKV · British Crown copyright · CC BY-SA 4.0"
WEST, SOUTH, EAST, NORTH = -12.0, 47.0, 4.0, 56.0
DLON, DLAT = 0.025, 0.02
MAX_HOURS = 54
WORKERS = 6

# Archive parameter: (GRIB code, name, units, packing step, level type, level)
SCALARS = {
    "wind_gust_at_10m": ((0, 2, 22), "Wind gust", "m/s", 0.01, 103, 10),
    "pressure_at_mean_sea_level": ((0, 3, 1), "Mean sea-level pressure", "Pa", 2.0, 101, 0),
    "temperature_at_screen_level": ((0, 0, 0), "Temperature", "K", 0.01, 103, 1.5),
}
VARIABLES = {"wind_gust_at_10m": "wind_speed_of_gust",
             "pressure_at_mean_sea_level": "air_pressure_at_sea_level",
             "temperature_at_screen_level": "air_temperature",
             "wind_speed_at_10m": "wind_speed",
             "wind_direction_at_10m": "wind_from_direction"}


def availability() -> dict:
    """Whether the optional packages for this feature are installed."""
    try:
        import h5py  # noqa: F401
    except ImportError:
        missing = "h5py" if np is not None else "numpy and h5py"
        return {"available": False, "attribution": ATTRIBUTION, "reason":
                f"UKV download needs {missing}. Run: python -m pip install -r requirements.txt"}
    if np is None:
        return {"available": False, "attribution": ATTRIBUTION,
                "reason": "UKV download needs numpy. Run: python -m pip install -r requirements.txt"}
    return {"available": True, "attribution": ATTRIBUTION, "reason": None}


def _get(url: str, attempts: int = 3) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "weather-comparison-client"})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                return response.read()
        except urllib.error.HTTPError:
            raise
        except OSError:
            if attempt + 1 == attempts:
                raise
            time.sleep(1 + attempt)
    raise AssertionError("unreachable")


def _exists(prefix: str) -> bool:
    query = urllib.parse.urlencode({"list-type": 2, "prefix": prefix, "max-keys": 1})
    return b"<Key>" in _get(f"{BUCKET}?{query}")


def file_key(run: datetime, lead: int, parameter: str) -> str:
    valid = run + timedelta(hours=lead)
    return (f"{PREFIX}{run:%Y%m%dT%H%MZ}/{valid:%Y%m%dT%H%MZ}-PT{lead:04d}H00M-{parameter}.nc")


def latest_run(hours: int, now: datetime | None = None, exists=_exists) -> datetime:
    """Newest run whose files are already published out to ``hours``."""
    latest = (now or datetime.now(timezone.utc)).replace(minute=0, second=0, microsecond=0)
    for age in range(1, 37):
        run = latest - timedelta(hours=age)
        if exists(file_key(run, hours, "wind_speed_at_10m")) and \
                exists(file_key(run, hours, "wind_direction_at_10m")):
            return run
    raise GribError(f"No Met Office UKV run from the last 36 hours reaches {hours} hours ahead")


def laea(lat, lon, lat0: float, lon0: float, semi_major: float, semi_minor: float):
    """Ellipsoidal Lambert azimuthal equal-area projection (Snyder 24-17 onwards)."""
    e2 = 1 - (semi_minor / semi_major) ** 2
    e = math.sqrt(e2)

    def q(sine):
        return (1 - e2) * (sine / (1 - e2 * sine * sine) -
                           np.log((1 - e * sine) / (1 + e * sine)) / (2 * e))

    pole = q(1.0)
    sin0, cos0 = math.sin(math.radians(lat0)), math.cos(math.radians(lat0))
    beta = np.arcsin(np.clip(q(np.sin(np.radians(lat))) / pole, -1, 1))
    beta0 = math.asin(q(sin0) / pole)
    radius = semi_major * math.sqrt(pole / 2)
    scale = semi_major * cos0 / math.sqrt(1 - e2 * sin0 * sin0) / (radius * math.cos(beta0))
    angle = np.radians(np.asarray(lon) - lon0)
    b = radius * np.sqrt(2 / (1 + math.sin(beta0) * np.sin(beta) +
                              math.cos(beta0) * np.cos(beta) * np.cos(angle)))
    return (b * scale * np.cos(beta) * np.sin(angle),
            b / scale * (math.cos(beta0) * np.sin(beta) - math.sin(beta0) * np.cos(beta) * np.cos(angle)))


class PackedValues:
    """A resampled field held as 16-bit integers until it reaches the cache."""

    def __init__(self, values, step: float):
        self.missing = np.isnan(values)
        self.missing = self.missing if self.missing.any() else None
        self.step = step
        low = float(np.nanmin(values)) if self.missing is None or not self.missing.all() else 0.0
        self.low = round(low / step)
        self.packed = np.clip(np.round(np.nan_to_num(values) / step) - self.low, 0, 65534).astype(np.uint16)

    def codes(self):
        return self.packed.astype(np.int64) + self.low, self.missing, 0.0, 1.0, self.step

    def __call__(self):
        codes, missing, _reference, _scale, step = self.codes()
        values = (codes * step).astype(np.float32)
        if missing is not None:
            values[missing] = np.nan
        return values


class Resampler:
    """Bilinear weights from the model's projected grid to the output grid."""

    def __init__(self, handle):
        x = np.asarray(handle["projection_x_coordinate"][...], dtype=np.float64)
        y = np.asarray(handle["projection_y_coordinate"][...], dtype=np.float64)
        attributes = handle["lambert_azimuthal_equal_area"].attrs
        number = lambda name: float(np.asarray(attributes[name]).ravel()[0])
        self.ni, self.nj = round((EAST - WEST) / DLON) + 1, round((NORTH - SOUTH) / DLAT) + 1
        lon, lat = np.meshgrid(WEST + np.arange(self.ni) * DLON, SOUTH + np.arange(self.nj) * DLAT)
        px, py = laea(lat.ravel(), lon.ravel(), number("latitude_of_projection_origin"),
                      number("longitude_of_projection_origin"), number("semi_major_axis"),
                      number("semi_minor_axis"))
        fx = (px + number("false_easting") - x[0]) / (x[1] - x[0])
        fy = (py + number("false_northing") - y[0]) / (y[1] - y[0])
        self.outside = (fx < 0) | (fy < 0) | (fx > len(x) - 1) | (fy > len(y) - 1)
        self.i = np.clip(np.floor(fx), 0, len(x) - 2).astype(np.int64)
        self.j = np.clip(np.floor(fy), 0, len(y) - 2).astype(np.int64)
        self.fx, self.fy = fx - self.i, fy - self.j
        self.grid = Grid(0, self.ni * self.nj, self.ni, self.nj, SOUTH, WEST, NORTH, EAST,
                         DLON, DLAT, 0x40)

    def __call__(self, data):
        i, j, fx, fy = self.i, self.j, self.fx, self.fy
        values = ((data[j, i] * (1 - fx) + data[j, i + 1] * fx) * (1 - fy) +
                  (data[j + 1, i] * (1 - fx) + data[j + 1, i + 1] * fx) * fy)
        values[self.outside] = np.nan
        return values


def _read(raw: bytes, parameter: str, run: datetime, lead: int):
    """Return the open file and its data after checking it is what was requested."""
    import h5py
    handle = h5py.File(io.BytesIO(raw), "r")
    name = VARIABLES[parameter]
    if name not in handle:
        name = next((key for key, item in handle.items() if item.ndim == 2 and "coordinates" in item.attrs), None)
        if name is None:
            raise GribError(f"The Met Office file for {parameter} has an unexpected layout")
    stamp = datetime.fromtimestamp(int(handle["time"][()]), timezone.utc)
    if stamp != run + timedelta(hours=lead):
        raise GribError(f"The Met Office file for {parameter} has an unexpected valid time")
    data = np.asarray(handle[name][...], dtype=np.float64)
    data[np.abs(data) > 1e10] = np.nan
    return handle, data


def download(hours: int, extras: bool = False, stop=None, progress=None,
             run: datetime | None = None) -> GribFile:
    """Fetch hourly fields of the newest suitable run as an ordinary forecast."""
    hours = max(1, min(MAX_HOURS, int(hours)))
    run = run or latest_run(hours)
    parameters = ["wind_speed_at_10m", "wind_direction_at_10m"] + (list(SCALARS) if extras else [])
    warnings: list[str] = []
    total, finished = (hours + 1) * len(parameters), 0
    resampler = None

    def fetch(job):
        lead, parameter = job
        if stop is not None and stop.is_set():
            return None
        try:
            return _get(BUCKET + file_key(run, lead, parameter))
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 404):
                return None  # Some parameters are not published for every hour.
            raise

    fields: list[Field] = []

    def add(code, name, units, step, level_type, level, lead, values):
        fields.append(Field(*code, name, units, run, run + timedelta(hours=lead), lead, level_type,
                            level, resampler.grid, 0, LazyValues(len(values), PackedValues(values, step))))

    with ThreadPoolExecutor(max_workers=WORKERS) as pool:
        # One hour or two at a time, so memory use does not grow with the horizon.
        for start in range(0, hours + 1, 2):
            jobs = [(lead, parameter) for lead in range(start, min(start + 2, hours + 1))
                    for parameter in parameters]
            wind: dict[tuple[int, str], object] = {}
            for (lead, parameter), raw in zip(jobs, pool.map(fetch, jobs)):
                if stop is not None and stop.is_set():
                    raise GribError("Download stopped")
                finished += 1
                if progress:
                    progress(finished, total, f"{run:%d %b %H}Z +{lead} h")
                if raw is None:
                    warnings.append(f"{parameter} is not published for +{lead} h")
                    continue
                handle, data = _read(raw, parameter, run, lead)
                with handle:
                    resampler = resampler or Resampler(handle)
                if parameter in SCALARS:
                    add(*SCALARS[parameter], lead, resampler(data))
                    continue
                wind[lead, parameter] = data
                speed = wind.get((lead, "wind_speed_at_10m"))
                direction = wind.get((lead, "wind_direction_at_10m"))
                if speed is None or direction is None:
                    continue
                # The archive gives the true direction the wind blows from. Components
                # are interpolated, never the angle.
                angle = np.radians(direction)
                add((0, 2, 2), "U wind component", "m/s", 0.01, 103, 10, lead, resampler(-speed * np.sin(angle)))
                add((0, 2, 3), "V wind component", "m/s", 0.01, 103, 10, lead, resampler(-speed * np.cos(angle)))
    if not fields:
        raise GribError("The Met Office archive returned no usable UKV fields")
    return GribFile(Path(f"Met Office UKV {run:%Y%m%dT%H%MZ}.nc"), 74, "UKV", run, fields, warnings)
