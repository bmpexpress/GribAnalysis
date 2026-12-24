"""Small GRIB2 reader for the milestone-one file set.

NumPy is used for unpacking when it is installed; without it the same results are
produced by slower pure-Python code.  ``inspect_file`` reads metadata only: the
values of each field are decoded when they are first needed.

The decoder deliberately supports a bounded subset: edition 2, regular latitude/
longitude grids (template 3.0), simple packing (5.0), complex packing (5.2), complex
packing with spatial differencing (5.3), and IEEE float data (5.4). Unsupported fields remain visible
in the inventory with a precise reason; they never crash the process.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from array import array
from collections import OrderedDict
import math
import mmap
import os
import struct
import threading
from pathlib import Path
from typing import Iterable

try:
    import numpy as np
except ImportError:  # The app stays usable, only slower, without NumPy.
    np = None

KNOTS_PER_MPS = 1.9438444924406

LAYER_ORDER = ("wind", "gust", "pressure", "temperature", "waves", "currents")


def _layer_key(field: "Field") -> str | None:
    code = (field.discipline, field.category, field.parameter)
    if code in ((0, 2, 2), (0, 2, 3)):
        return "wind"
    if code == (0, 2, 22):
        return "gust"
    if field.name in ("Pressure", "Mean sea-level pressure"):
        return "pressure"
    if field.name == "Temperature":
        return "temperature"
    if code in ((10, 1, 2), (10, 1, 3)):
        return "currents"
    if "wave" in field.name.lower() or "swell" in field.name.lower():
        return "waves"
    return None


def _plain(field: "Field"):
    values = field.data()
    return [] if values is None else values


def _display_value(layer: str, value: float) -> float:
    if layer in ("gust", "currents"):
        return value * KNOTS_PER_MPS
    if layer == "pressure":
        return value / 100.0
    if layer == "temperature":
        return value - 273.15
    return value


def _display_units(layer: str, field: "Field" | None = None) -> str:
    return {"wind": "kn", "gust": "kn", "pressure": "hPa",
            "temperature": "°C", "currents": "kn"}.get(
                layer, field.units if field else "")


class GribError(ValueError):
    pass


class UnsupportedGribError(GribError):
    pass


def _u(data: bytes, offset: int, length: int) -> int:
    return int.from_bytes(data[offset:offset + length], "big", signed=False)


def _signed_magnitude(data: bytes, offset: int, length: int) -> int:
    raw = _u(data, offset, length)
    sign = 1 << (length * 8 - 1)
    return -(raw & (sign - 1)) if raw & sign else raw


def _f32(data: bytes, offset: int) -> float:
    return struct.unpack(">f", data[offset:offset + 4])[0]


def _nan(value: float) -> float | None:
    return None if math.isnan(value) else float(value)


class ValueCache:
    """Bounded least-recently-used store of decoded fields shared by all files."""

    def __init__(self, max_bytes: int = 256 * 1024 * 1024):
        self.max_bytes = max_bytes
        self.bytes = 0
        self._items: OrderedDict[int, object] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, key: int):
        with self._lock:
            values = self._items.get(key)
            if values is not None:
                self._items.move_to_end(key)
            return values

    def put(self, key: int, values) -> None:
        with self._lock:
            old = self._items.pop(key, None)
            if old is not None:
                self.bytes -= len(old) * 4
            self._items[key] = values
            self.bytes += len(values) * 4
            while self.bytes > self.max_bytes and len(self._items) > 1:
                _key, dropped = self._items.popitem(last=False)
                self.bytes -= len(dropped) * 4

    def discard(self, key: int) -> None:
        with self._lock:
            old = self._items.pop(key, None)
            if old is not None:
                self.bytes -= len(old) * 4


VALUE_CACHE = ValueCache()


class LazyValues:
    """Stand-in for a value list that decodes on first use.

    ``len()`` is known from the metadata, so checks such as ``if field.values`` do
    not trigger a decode.
    """
    __slots__ = ("count", "_loader", "_key")
    _next_key = 0
    _key_lock = threading.Lock()

    def __init__(self, count: int, loader):
        self.count = count
        self._loader = loader
        with LazyValues._key_lock:
            LazyValues._next_key += 1
            self._key = LazyValues._next_key

    def __len__(self) -> int:
        return self.count

    def load(self):
        values = VALUE_CACHE.get(self._key)
        if values is None:
            values = self._loader()
            VALUE_CACHE.put(self._key, values)
        return values

    def codes(self):
        """Packed integers when the source has them, for the lossless cache."""
        method = getattr(self._loader, "codes", None)
        return method() if method else None

    def release(self) -> None:
        VALUE_CACHE.discard(self._key)

    def __getitem__(self, index):
        return self.load()[index]

    def __iter__(self):
        return iter(self.load())


class SourceUnavailable(GribError):
    """The source could not be read now; the field itself is not faulty."""


class SourceField:
    """Reads and decodes one field from the unmodified source file."""
    __slots__ = ("path", "stamp", "section5", "bitmap_at", "data_at", "point_count")

    def __init__(self, path, stamp, section5, bitmap_at, data_at, point_count):
        self.path, self.stamp, self.section5 = path, stamp, section5
        self.bitmap_at, self.data_at, self.point_count = bitmap_at, data_at, point_count

    def _read(self) -> tuple[bytes | None, bytes]:
        try:
            with open(self.path, "rb") as handle:
                info = os.fstat(handle.fileno())
                if (info.st_size, info.st_mtime_ns) != self.stamp:
                    raise SourceUnavailable(f"{Path(self.path).name} changed after it was scanned; scan the folder again")
                section6 = None
                if self.bitmap_at:
                    handle.seek(self.bitmap_at[0]); section6 = handle.read(self.bitmap_at[1])
                handle.seek(self.data_at[0])
                return section6, handle.read(self.data_at[1])
        except OSError as exc:
            raise SourceUnavailable(f"{Path(self.path).name} could not be read: {exc}") from exc

    def __call__(self):
        section6, section7 = self._read()
        return _decode_field(self.section5, section6, section7, self.point_count)[1]

    def codes(self):
        if np is None or _u(self.section5, 9, 2) == 4:
            return None
        section6, section7 = self._read()
        return _field_codes(self.section5, section6, section7, self.point_count)


class BitReader:
    def __init__(self, data: bytes):
        self.data = data
        self.bit = 0

    def read(self, width: int) -> int:
        if width == 0:
            return 0
        end_bit = self.bit + width
        if width < 0 or end_bit > len(self.data) * 8:
            raise GribError("Packed data ended unexpectedly")
        start_byte = self.bit >> 3
        end_byte = (end_bit + 7) >> 3
        packed = int.from_bytes(self.data[start_byte:end_byte], "big")
        unused_tail = end_byte * 8 - end_bit
        self.bit = end_bit
        return (packed >> unused_tail) & ((1 << width) - 1)

    def align_byte(self) -> None:
        """Advance over GRIB's zero padding between packed table groups."""
        self.bit = (self.bit + 7) // 8 * 8


@dataclass(slots=True)
class Grid:
    template: int
    point_count: int
    ni: int | None = None
    nj: int | None = None
    lat1: float | None = None
    lon1: float | None = None
    lat2: float | None = None
    lon2: float | None = None
    di: float | None = None
    dj: float | None = None
    scan_mode: int = 0

    @property
    def extent(self) -> tuple[float, float, float, float] | None:
        if None in (self.lat1, self.lon1, self.lat2, self.lon2):
            return None
        lons = [self.lon1, self.lon2]
        lats = [self.lat1, self.lat2]
        return min(lons), min(lats), max(lons), max(lats)

    def coordinates(self) -> Iterable[tuple[float, float]]:
        if self.template != 0 or None in (self.ni, self.nj, self.lat1, self.lon1, self.di, self.dj):
            raise UnsupportedGribError(f"Grid template {self.template} is not coordinate-decodable")
        ni, nj = int(self.ni), int(self.nj)
        i_sign = -1 if self.scan_mode & 0x80 else 1
        j_sign = 1 if self.scan_mode & 0x40 else -1
        adjacent_j = bool(self.scan_mode & 0x20)
        alternating = bool(self.scan_mode & 0x10)
        if adjacent_j:
            for i in range(ni):
                js = range(nj - 1, -1, -1) if alternating and i % 2 else range(nj)
                for j in js:
                    yield self.lat1 + j_sign * j * self.dj, _normalise_lon(self.lon1 + i_sign * i * self.di)
        else:
            for j in range(nj):
                iseq = range(ni - 1, -1, -1) if alternating and j % 2 else range(ni)
                for i in iseq:
                    yield self.lat1 + j_sign * j * self.dj, _normalise_lon(self.lon1 + i_sign * i * self.di)

    @property
    def is_regular(self) -> bool:
        return (self.template == 0 and None not in (self.lat1, self.lon1) and
                bool(self.ni and self.nj and self.di and self.dj))

    @property
    def wraps(self) -> bool:
        return self.ni * self.di >= 359.9

    def flat_index(self, row, col):
        """Position in the packed data of a cell counted from the north-west corner.

        Accepts integers or NumPy integer arrays.
        """
        ni, nj = int(self.ni), int(self.nj)
        i = ni - 1 - col if self.scan_mode & 0x80 else col
        j = nj - 1 - row if self.scan_mode & 0x40 else row
        alternating = 1 if self.scan_mode & 0x10 else 0
        if self.scan_mode & 0x20:
            return i * nj + j + alternating * (i % 2) * (nj - 1 - 2 * j)
        return j * ni + i + alternating * (j % 2) * (ni - 1 - 2 * i)

    @property
    def north_west(self) -> tuple[float, float]:
        north = self.lat1 + (self.nj - 1) * self.dj if self.scan_mode & 0x40 else self.lat1
        west = self.lon1 - (self.ni - 1) * self.di if self.scan_mode & 0x80 else self.lon1
        return north, west

    def nearest_index(self, lat: float, lon: float) -> int:
        """Index of the closest grid point; points outside use the nearest edge."""
        north, west = self.north_west
        row = min(self.nj - 1, max(0, round((north - lat) / self.dj)))
        offset, span = (lon - west) % 360, (self.ni - 1) * self.di
        if self.wraps:
            col = round(offset / self.di) % self.ni
        elif offset <= span:
            col = min(self.ni - 1, round(offset / self.di))
        else:
            col = self.ni - 1 if offset - span <= 360 - offset else 0
        return int(self.flat_index(row, col))


@dataclass(slots=True)
class Field:
    discipline: int
    category: int
    parameter: int
    name: str
    units: str
    reference_time: datetime
    valid_time: datetime
    forecast_hours: float
    level_type: int
    level_value: float | None
    grid: Grid
    data_template: int
    values: "list[float] | array | LazyValues | None" = None
    decode_error: str | None = None
    # Values already looked up, by grid index (stations and boat history).
    samples: dict[int, float | None] = field(default_factory=dict, repr=False, compare=False)

    def data(self):
        """Decoded values, or None when they cannot be read or decoded."""
        values = self.values
        if not isinstance(values, LazyValues):
            return values
        try:
            return values.load()
        except SourceUnavailable:
            return None
        except Exception as exc:
            self.values, self.decode_error = None, str(exc)
            return None

    def value_at(self, lat: float, lon: float) -> float | None:
        if self.values is None:
            return None
        if self.grid.is_regular:
            index = self.grid.nearest_index(lat, lon)
        else:
            index, best = None, float("inf")
            for position, (plat, plon) in enumerate(self.grid.coordinates()):
                distance = (plat - lat) ** 2 + ((plon - lon) * math.cos(math.radians(lat))) ** 2
                if distance < best:
                    index, best = position, distance
        if index is None:
            return None
        if index in self.samples:
            return self.samples[index]
        values = self.data()
        if values is None or index >= len(values):
            return None
        self.samples[index] = result = _nan(values[index])
        return result


@dataclass(slots=True)
class GribFile:
    path: Path
    centre: int
    model: str
    reference_time: datetime
    fields: list[Field] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def extent(self) -> tuple[float, float, float, float] | None:
        extents = [f.grid.extent for f in self.fields if f.grid.extent]
        if not extents:
            return None
        return (min(e[0] for e in extents), min(e[1] for e in extents),
                max(e[2] for e in extents), max(e[3] for e in extents))

    def wind_at(self, lat: float, lon: float, when: datetime) -> dict | None:
        u_fields = [f for f in self.fields if (f.discipline, f.category, f.parameter) == (0, 2, 2) and f.values]
        v_fields = [f for f in self.fields if (f.discipline, f.category, f.parameter) == (0, 2, 3) and f.values]
        if not u_fields or not v_fields:
            return None
        u = min(u_fields, key=lambda f: abs((f.valid_time - when).total_seconds()))
        v_candidates = [f for f in v_fields if f.valid_time == u.valid_time] or v_fields
        v = min(v_candidates, key=lambda f: abs((f.valid_time - u.valid_time).total_seconds()))
        uval, vval = u.value_at(lat, lon), v.value_at(lat, lon)
        if uval is None or vval is None:
            return None
        speed = math.hypot(uval, vval) * KNOTS_PER_MPS
        direction = (180 + math.degrees(math.atan2(uval, vval))) % 360
        return {"valid_time": u.valid_time.isoformat(), "speed_kn": round(speed, 2),
                "direction_deg": round(direction), "u_ms": uval, "v_ms": vval}

    @property
    def map_times(self) -> list[datetime]:
        """Valid times that contain decoded data on a plottable grid."""
        return sorted({field.valid_time for field in self.fields
                       if field.values is not None and field.grid.template == 0})

    def layer_catalog(self) -> dict:
        """Describe usable layers without forcing the UI to infer GRIB codes."""
        catalog = {}
        for key in LAYER_ORDER:
            fields = [field for field in self.fields if _layer_key(field) == key
                      and field.values is not None and field.grid.template == 0]
            if not fields:
                continue
            if key in ("wind", "currents"):
                pairs = []
                u_code, v_code = ((0, 2, 2), (0, 2, 3)) if key == "wind" else ((10, 1, 2), (10, 1, 3))
                for when in sorted({field.valid_time for field in fields}):
                    at_time = [field for field in fields if field.valid_time == when]
                    if any((f.discipline, f.category, f.parameter) == u_code for f in at_time) and \
                       any((f.discipline, f.category, f.parameter) == v_code for f in at_time):
                        pairs.append(when)
                times = pairs
            else:
                times = sorted({field.valid_time for field in fields})
            if times:
                catalog[key] = {"id": key, "label": {"wind": "Mean wind",
                    "gust": "Wind gust", "pressure": "Pressure",
                    "temperature": "Temperature", "waves": "Waves",
                    "currents": "Currents"}[key],
                    "units": _display_units(key, fields[0]),
                    "times": [value.isoformat() for value in times]}
        return catalog

    def point_values(self, lat: float, lon: float, when: datetime) -> dict:
        """Return all supported values at one point and one exact valid time."""
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        output: dict[str, dict] = {}
        wind = self.wind_at(lat, lon, when)
        if wind and wind["valid_time"] == when.isoformat():
            output["wind"] = {"value": wind["speed_kn"], "units": "kn",
                              "direction_deg": wind["direction_deg"]}
        for key in ("gust", "pressure", "temperature", "waves"):
            candidates = [field for field in self.fields if field.valid_time == when
                          and field.values is not None and _layer_key(field) == key]
            if not candidates:
                continue
            preferred = {"Wind gust": 0, "Significant wave height": 0,
                         "Mean sea-level pressure": 0, "Temperature": 0}
            field = min(candidates, key=lambda value: (preferred.get(value.name, 9), value.name))
            value = field.value_at(lat, lon)
            if value is not None:
                output[key] = {"value": round(_display_value(key, value), 3),
                               "units": _display_units(key, field),
                               "parameter": field.name}
        # Current vectors use the same direction convention as wind for a compact
        # display; the label makes clear that this is a current direction.
        u_fields = [f for f in self.fields if f.valid_time == when and f.values is not None
                    and (f.discipline, f.category, f.parameter) == (10, 1, 2)]
        v_fields = [f for f in self.fields if f.valid_time == when and f.values is not None
                    and (f.discipline, f.category, f.parameter) == (10, 1, 3)]
        if u_fields and v_fields:
            u_value, v_value = u_fields[0].value_at(lat, lon), v_fields[0].value_at(lat, lon)
            if u_value is not None and v_value is not None:
                output["currents"] = {"value": round(math.hypot(u_value, v_value) * KNOTS_PER_MPS, 3),
                                      "units": "kn",
                                      "direction_deg": round((180 + math.degrees(math.atan2(u_value, v_value))) % 360)}
        return output

    def _select_fields(self, target: datetime, layer: str) -> tuple[Field, ...]:
        """The field, or matching U/V pair, that represents a layer at one time."""
        fields = [f for f in self.fields if f.valid_time == target and f.values is not None
                  and f.grid.is_regular and _layer_key(f) == layer]
        if layer in ("wind", "currents"):
            u_code, v_code = ((0, 2, 2), (0, 2, 3)) if layer == "wind" else ((10, 1, 2), (10, 1, 3))
            for u in (f for f in fields if (f.discipline, f.category, f.parameter) == u_code):
                for v in (f for f in fields if (f.discipline, f.category, f.parameter) == v_code):
                    if (self._grid_key(u) == self._grid_key(v) and
                            (u.level_type, u.level_value) == (v.level_type, v.level_value)):
                        return u, v
            return ()
        if not fields:
            return ()
        return (min(fields, key=lambda f: (PREFERRED_FIELDS.get(f.name, 99), f.name)),)

    def map_window(self, when: datetime, layer: str, bounds: tuple[float, float, float, float],
                   max_cols: int = 300, max_rows: int = 200) -> dict:
        """Regular grid of values covering ``bounds`` (west, south, east, north).

        Every returned node is a native grid node.  The thinning step is a power of
        two counted from the grid's own corner, so nodes do not move when the map
        is panned, and the colour range comes from the whole field.
        """
        if layer not in LAYER_ORDER:
            raise ValueError(f"Unknown forecast layer: {layer}")
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        unavailable = {"kind": "unavailable", "layer": layer, "available": False,
                       "valid_time": when.isoformat(), "reason": "no_usable_matches",
                       "message": f"No usable {layer} field exists at the selected valid time"}
        selected = self._select_fields(when, layer)
        arrays = [f.data() for f in selected]
        if not selected or any(values is None for values in arrays):
            errors = [f.decode_error for f in selected if f.decode_error]
            if selected:
                unavailable.update(reason="not_readable", message=errors[0] if errors else
                                   "The source file could not be read; scan the folder again")
            return unavailable
        first, grid = selected[0], selected[0].grid
        low, high = _value_range(layer, arrays)
        west, south, east, north = bounds
        top, left = grid.north_west
        row0, row1 = math.floor((top - north) / grid.dj), math.ceil((top - south) / grid.dj)
        if grid.wraps:
            offset = (west - left) % 360
            left = west - offset
            col0 = math.floor(offset / grid.di)
            col1 = min(col0 + grid.ni - 1, math.ceil((offset + east - west) / grid.di))
        else:
            col0, col1 = math.floor((west - left) / grid.di), math.ceil((east - left) / grid.di)
            col0, col1 = max(0, col0), min(grid.ni - 1, col1)
        row0, row1 = max(0, row0), min(grid.nj - 1, row1)
        step = 1
        while (col1 - col0) / step > max_cols or (row1 - row0) / step > max_rows:
            step *= 2
        rows = range(row0 // step * step, row1 + 1, step)
        cols = range(col0 // step * step, col1 + 1, step)
        result = {"kind": "vector" if len(selected) == 2 else "scalar", "layer": layer,
                  "available": True, "valid_time": when.isoformat(),
                  "parameter": {"wind": "Mean wind", "currents": "Ocean current"}.get(layer, first.name),
                  "units": _display_units(layer, first), "level_type": first.level_type,
                  "level_value": first.level_value, "extent": grid.extent,
                  "source_point_count": grid.point_count, "minimum": low, "maximum": high,
                  "native_spacing": [grid.di, grid.dj], "step": step,
                  "grid": {"north": top - rows.start * grid.dj, "west": left + cols.start * grid.di,
                           "dlat": step * grid.dj, "dlon": step * grid.di,
                           "rows": max(0, len(rows)), "cols": max(0, len(cols))}}
        names = ("u", "v") if len(selected) == 2 else ("values",)
        for name, values in zip(names, arrays):
            result["grid"][name] = _window_values(grid, values, rows, cols, layer, name)
        return result

    @staticmethod
    def _grid_key(field: Field) -> tuple:
        grid = field.grid
        return (grid.template, grid.point_count, grid.ni, grid.nj, grid.lat1,
                grid.lon1, grid.lat2, grid.lon2, grid.di, grid.dj, grid.scan_mode)

    def map_layer(self, when: datetime, max_points: int = 900,
                  layer: str | None = None) -> dict:
        """Return a bounded set of decoded values for the nearest valid time.

        A matching U/V pair is preferred and returned as wind vectors.  Forecasts
        without vector wind (for example the wave sample) fall back to a decoded
        scalar field.  The spatial sub-sampling is deterministic and keeps the
        local HTTP response and canvas rendering responsive on the target laptop.
        """
        times = self.map_times
        if not times:
            raise UnsupportedGribError("This forecast has no decoded fields on a plottable grid")
        if when.tzinfo is None:
            when = when.replace(tzinfo=timezone.utc)
        # Stage 4B keeps the selected valid time authoritative. In particular, a
        # missing gust must not move the timeline to a different valid time.
        target = when if layer else min(times, key=lambda value: abs((value - when).total_seconds()))
        fields = [field for field in self.fields
                  if field.valid_time == target and field.values is not None
                  and field.grid.template == 0]

        if layer:
            if layer not in LAYER_ORDER:
                raise ValueError(f"Unknown forecast layer: {layer}")
            fields = [field for field in fields if _layer_key(field) == layer]
            if not fields:
                return {"kind": "unavailable", "layer": layer, "available": False,
                        "valid_time": target.isoformat(),
                        "reason": "no_usable_matches",
                        "message": f"No usable {layer} field exists at the selected valid time"}

        vector_layer = layer if layer in ("wind", "currents") else "wind"
        u_code, v_code = (((10, 1, 2), (10, 1, 3)) if vector_layer == "currents"
                          else ((0, 2, 2), (0, 2, 3)))
        u_fields = [field for field in fields
                    if (field.discipline, field.category, field.parameter) == u_code]
        v_fields = [field for field in fields
                    if (field.discipline, field.category, field.parameter) == v_code]
        pair: tuple[Field, Field] | None = None
        for u_field in u_fields:
            match = next((v_field for v_field in v_fields
                          if self._grid_key(v_field) == self._grid_key(u_field)
                          and v_field.level_type == u_field.level_type
                          and v_field.level_value == u_field.level_value), None)
            if match:
                pair = (u_field, match)
                break

        if pair:
            u_field, v_field = pair
            coordinates = u_field.grid.coordinates()
            values = zip(_plain(u_field), _plain(v_field))
            stride = max(1, math.ceil(u_field.grid.point_count / max(1, max_points)))
            points = []
            speeds = []
            for index, ((lat, lon), (u_value, v_value)) in enumerate(zip(coordinates, values)):
                if index % stride or math.isnan(u_value) or math.isnan(v_value):
                    continue
                speed = math.hypot(u_value, v_value) * KNOTS_PER_MPS
                direction = (180 + math.degrees(math.atan2(u_value, v_value))) % 360
                speeds.append(speed)
                points.append({"lat": round(lat, 6), "lon": round(lon, 6),
                               "u_ms": round(u_value, 4), "v_ms": round(v_value, 4),
                               "speed_kn": round(speed, 2),
                               "direction_deg": round(direction)})
            if points:
                return {"kind": ("vector" if layer else "wind"), "layer": vector_layer, "available": True,
                        "parameter": "Mean wind" if vector_layer == "wind" else "Ocean current",
                        "units": "kn", "valid_time": target.isoformat(),
                        "level_type": u_field.level_type, "level_value": u_field.level_value,
                        "extent": u_field.grid.extent, "point_count": len(points),
                        "source_point_count": u_field.grid.point_count,
                        "minimum": round(min(speeds), 2), "maximum": round(max(speeds), 2),
                        "points": points}

        if not fields:
            return {"kind": "unavailable", "layer": layer or "auto", "available": False,
                    "valid_time": target.isoformat(), "reason": "no_usable_matches",
                    "message": "The selected valid time has no usable decoded field"}
        field = min(fields, key=lambda item: (PREFERRED_FIELDS.get(item.name, 99), item.name))
        stride = max(1, math.ceil(field.grid.point_count / max(1, max_points)))
        points = []
        plotted_values = []
        for index, ((lat, lon), value) in enumerate(zip(field.grid.coordinates(), _plain(field))):
            if index % stride or math.isnan(value):
                continue
            value = _display_value(layer, value) if layer else value
            plotted_values.append(value)
            points.append({"lat": round(lat, 6), "lon": round(lon, 6),
                           "value": round(value, 4)})
        if not points:
            raise UnsupportedGribError("The selected valid time contains no finite decoded values")
        layer_key = layer or _layer_key(field) or "scalar"
        return {"kind": "scalar", "layer": layer_key, "available": True,
                "parameter": field.name, "units": _display_units(layer_key, field) if layer else field.units,
                "valid_time": target.isoformat(), "level_type": field.level_type,
                "level_value": field.level_value, "extent": field.grid.extent,
                "point_count": len(points), "source_point_count": field.grid.point_count,
                "minimum": round(min(plotted_values), 4),
                "maximum": round(max(plotted_values), 4), "points": points}


PREFERRED_FIELDS = {"Wind gust": 0, "Significant wave height": 1, "Mean wave period": 2,
                    "Temperature": 3, "Mean sea-level pressure": 4, "Pressure": 5}


def _window_values(grid: Grid, values, rows: range, cols: range, layer: str, name: str) -> list:
    """Display values north to south, west to east; None marks missing data."""
    digits, scalar = 3, name == "values"
    if np is not None:
        index = grid.flat_index(np.arange(rows.start, rows.stop, rows.step)[:, None],
                                np.arange(cols.start, cols.stop, cols.step)[None, :] % grid.ni)
        picked = np.asarray(values, dtype=np.float64)[index.ravel()]
        if scalar:
            picked = _display_value(layer, picked)
        missing = np.isnan(picked)
        output = np.round(picked, digits).tolist()
        for position in np.flatnonzero(missing).tolist():
            output[position] = None
        return output
    output = []
    for row in rows:
        for col in cols:
            value = _nan(values[grid.flat_index(row, col % grid.ni)])
            if value is not None:
                value = round(_display_value(layer, value) if scalar else value, digits)
            output.append(value)
    return output


def _value_range(layer: str, arrays: list) -> tuple[float | None, float | None]:
    """Minimum and maximum of the whole field in display units."""
    if np is not None:
        data = [np.asarray(values, dtype=np.float32) for values in arrays]
        merged = np.hypot(*data) if len(data) == 2 else data[0]
        finite = merged[~np.isnan(merged)]
        if not finite.size:
            return None, None
        low, high = float(finite.min()), float(finite.max())
    else:
        merged = (math.hypot(*pair) for pair in zip(*arrays)) if len(arrays) == 2 else arrays[0]
        finite = [value for value in merged if not math.isnan(value)]
        if not finite:
            return None, None
        low, high = min(finite), max(finite)
    if len(arrays) == 2:
        return round(low * KNOTS_PER_MPS, 2), round(high * KNOTS_PER_MPS, 2)
    return round(_display_value(layer, low), 4), round(_display_value(layer, high), 4)


def _normalise_lon(lon: float) -> float:
    return lon - 360 if lon > 180 else lon


def _time_delta(unit: int, value: int) -> timedelta:
    factors = {0: timedelta(minutes=1), 1: timedelta(hours=1), 2: timedelta(days=1),
               10: timedelta(hours=3), 11: timedelta(hours=6), 12: timedelta(hours=12),
               13: timedelta(seconds=1)}
    if unit not in factors:
        raise UnsupportedGribError(f"Forecast time unit {unit} is unsupported")
    return factors[unit] * value


def _parameter(discipline: int, category: int, parameter: int) -> tuple[str, str]:
    table = {
        (0, 2, 2): ("U wind component", "m/s"),
        (0, 2, 3): ("V wind component", "m/s"),
        (0, 2, 22): ("Wind gust", "m/s"),
        (0, 0, 0): ("Temperature", "K"),
        (0, 1, 8): ("Total precipitation", "kg/m²"),
        (0, 6, 1): ("Total cloud cover", "%"),
        (0, 3, 0): ("Pressure", "Pa"),
        (0, 3, 1): ("Mean sea-level pressure", "Pa"),
        (10, 0, 3): ("Significant wave height", "m"),
        (10, 0, 4): ("Wind-wave direction", "degrees"),
        (10, 0, 5): ("Significant wind-wave height", "m"),
        (10, 0, 6): ("Mean wind-wave period", "s"),
        (10, 0, 7): ("Swell direction", "degrees"),
        (10, 0, 8): ("Significant swell height", "m"),
        (10, 0, 9): ("Mean swell period", "s"),
        (10, 0, 10): ("Primary wave direction", "degrees"),
        (10, 0, 11): ("Primary wave mean period", "s"),
        (10, 1, 2): ("U current component", "m/s"),
        (10, 1, 3): ("V current component", "m/s"),
    }
    return table.get((discipline, category, parameter),
                     (f"Discipline {discipline} / category {category} / parameter {parameter}", ""))


def _parse_grid(section: bytes) -> Grid:
    point_count = _u(section, 6, 4)
    template = _u(section, 12, 2)
    if template != 0:
        return Grid(template=template, point_count=point_count)
    ni, nj = _u(section, 30, 4), _u(section, 34, 4)
    basic_angle, subdivisions = _u(section, 38, 4), _u(section, 42, 4)
    scale = (basic_angle / subdivisions) if basic_angle and subdivisions else 1e-6
    return Grid(template=0, point_count=point_count, ni=ni, nj=nj,
                lat1=_signed_magnitude(section, 46, 4) * scale,
                lon1=_normalise_lon(_signed_magnitude(section, 50, 4) * scale),
                lat2=_signed_magnitude(section, 55, 4) * scale,
                lon2=_normalise_lon(_signed_magnitude(section, 59, 4) * scale),
                di=_u(section, 63, 4) * scale, dj=_u(section, 67, 4) * scale,
                scan_mode=section[71])


def _scaled_surface(scale_factor: int, raw: int) -> float | None:
    if scale_factor == 255 or raw == 0xFFFFFFFF:
        return None
    signed_scale = -(scale_factor & 0x7F) if scale_factor & 0x80 else scale_factor
    return raw * (10 ** -signed_scale)


def _decode_simple(template: bytes, payload: bytes, count: int) -> list[float]:
    reference, binary, decimal, bits = _f32(template, 11), _signed_magnitude(template, 15, 2), _signed_magnitude(template, 17, 2), template[19]
    if bits == 0:
        return [reference * (10 ** -decimal)] * count
    if len(payload) * 8 < count * bits:
        raise GribError("Packed data ended unexpectedly")
    if bits in (8, 16, 32):
        scale2, scale10 = 2 ** binary, 10 ** -decimal
        code = {8: "B", 16: "H", 32: "I"}[bits]
        if bits == 8:
            packed = memoryview(payload)[:count]
            return [(reference + value * scale2) * scale10 for value in packed]
        packed_bytes = memoryview(payload)[:count * (bits // 8)]
        return [(reference + value * scale2) * scale10
                for (value,) in struct.iter_unpack(">" + code, packed_bytes)]
    values: list[float] = []
    byte_position = 0
    buffer = 0
    buffered_bits = 0
    mask = (1 << bits) - 1
    scale2, scale10 = 2 ** binary, 10 ** -decimal
    append = values.append
    for _ in range(count):
        while buffered_bits < bits:
            buffer = (buffer << 8) | payload[byte_position]
            byte_position += 1
            buffered_bits += 8
        buffered_bits -= bits
        packed = (buffer >> buffered_bits) & mask
        if buffered_bits:
            buffer &= (1 << buffered_bits) - 1
        else:
            buffer = 0
        append((reference + packed * scale2) * scale10)
    return values


def _decode_ieee(template: bytes, payload: bytes, count: int) -> list[float]:
    precision = template[11]
    if precision != 1:
        raise UnsupportedGribError(f"IEEE precision code {precision} is unsupported")
    if len(payload) < count * 4:
        raise GribError("IEEE payload is shorter than declared value count")
    return list(struct.unpack(f">{count}f", payload[:count * 4]))


def _unpack_bits(data, starts, widths):
    """Read big-endian unsigned integers of up to 56 bits at any bit position."""
    raw = np.zeros(len(data) + 8, dtype=np.uint8)
    raw[:len(data)] = np.frombuffer(data, dtype=np.uint8)
    words = np.ndarray((len(data) + 1,), dtype=">u8", buffer=raw, strides=(1,))
    picked = words[starts >> 3].astype(np.uint64)
    shift = (64 - (starts & 7) - widths).astype(np.uint64)
    mask = (np.uint64(1) << np.asarray(widths).astype(np.uint64)) - np.uint64(1)
    # A shift of 64 only occurs for zero-width values, which the mask clears.
    return ((picked >> np.minimum(shift, np.uint64(63))) & mask).astype(np.int64)


def _complex_header(template: bytes, payload: bytes) -> dict:
    if _u(template, 9, 2) == 2:  # The same packing without spatial differencing.
        order = size = 0
        descriptors = [0]
    else:
        order, size = template[47], template[48]
        if order not in (1, 2):
            raise UnsupportedGribError(f"Spatial differencing order {order} is unsupported")
        if not size or len(payload) < (order + 1) * size:
            raise GribError("Spatial differencing descriptors are missing")
        descriptors = [_signed_magnitude(payload, i * size, size) for i in range(order + 1)]
    return {"ref_bits": template[19], "missing": template[22], "groups": _u(template, 31, 4),
            "width_ref": template[35], "width_bits": template[36],
            "length_ref": _u(template, 37, 4), "length_inc": template[41],
            "last_length": _u(template, 42, 4), "length_bits": template[46],
            "order": order, "initial": descriptors[:-1], "min_diff": descriptors[-1],
            "body": payload[(order + 1) * size:] if order else payload}


def _complex_codes_numpy(template: bytes, payload: bytes, count: int):
    """Integers before scaling, and a mask of missing points (or None)."""
    h = _complex_header(template, payload)
    body, groups = h["body"], h["groups"]
    position = 0

    def table(bits: int):
        nonlocal position
        if position + groups * bits > len(body) * 8:
            raise GribError("Packed data ended unexpectedly")
        result = _unpack_bits(body, position + np.arange(groups, dtype=np.int64) * bits, np.int64(bits)) \
            if bits else np.zeros(groups, dtype=np.int64)
        position = (position + groups * bits + 7) // 8 * 8
        return result

    refs = table(h["ref_bits"])
    widths = h["width_ref"] + table(h["width_bits"])
    lengths = h["length_ref"] + table(h["length_bits"]) * h["length_inc"]
    if groups:
        lengths[-1] = h["last_length"]
    total = int(lengths.sum())
    if total < count:
        raise GribError(f"Decoded {total} values; expected {count}")
    if position + int((lengths * widths).sum()) > len(body) * 8:
        raise GribError("Packed data ended unexpectedly")
    if groups and int(widths.max()) > 56:
        raise UnsupportedGribError("Packed values wider than 56 bits are unsupported")
    each_width = np.repeat(widths, lengths)
    ends = np.cumsum(each_width)
    codes = _unpack_bits(body, position + ends - each_width, each_width)
    each_ref = np.repeat(refs, lengths)
    residuals = (each_ref + codes)[:count]
    missing = None
    if h["missing"]:
        # All ones is the primary missing value; one less is the secondary one.
        # In a constant (zero-width) group the group reference carries the mark.
        constant = each_width == 0
        marker = np.where(constant, (1 << h["ref_bits"]) - 1,
                          (np.int64(1) << np.minimum(each_width, 62)) - 1)
        tested = np.where(constant, each_ref, codes)
        missing = tested == marker
        if h["missing"] == 2:
            missing |= tested == marker - 1
        missing = missing[:count]
        if not missing.any():
            missing = None
    present = residuals if missing is None else residuals[~missing]
    # The first ``order`` packed values are placeholders for the stored originals.
    order, initial = h["order"], h["initial"]
    steps = present + h["min_diff"]
    if order == 0:
        rebuilt = steps
    elif order == 1:
        steps[:1] = initial[:1]
        rebuilt = np.cumsum(steps)
    else:
        rebuilt = steps
        if len(steps) > 1:
            steps[1] = initial[1] - initial[0]
            steps[0] = 0
            rebuilt = np.cumsum(np.cumsum(steps)) + initial[0]
        elif len(steps):
            rebuilt[0] = initial[0]
    if missing is None:
        return rebuilt, None
    output = np.zeros(count, dtype=np.int64)
    output[~missing] = rebuilt
    return output, missing


def _complex_codes_python(template: bytes, payload: bytes, count: int) -> list[int | None]:
    h = _complex_header(template, payload)
    reader, groups, missing_mode = BitReader(h["body"]), h["groups"], h["missing"]
    refs = [reader.read(h["ref_bits"]) for _ in range(groups)]
    reader.align_byte()
    widths = [h["width_ref"] + reader.read(h["width_bits"]) for _ in range(groups)]
    reader.align_byte()
    lengths = [h["length_ref"] + reader.read(h["length_bits"]) * h["length_inc"] for _ in range(groups)]
    reader.align_byte()
    if lengths:
        lengths[-1] = h["last_length"]

    def markers(bits: int) -> tuple[int, ...]:
        top = (1 << bits) - 1
        return () if not missing_mode else (top,) if missing_mode == 1 else (top, top - 1)

    order, initial, min_diff = h["order"], h["initial"], h["min_diff"]
    output: list[int | None] = []
    seen = before = last = 0
    for ref, width, length in zip(refs, widths, lengths):
        absent = markers(width or h["ref_bits"])
        for _ in range(length):
            code = reader.read(width)
            if absent and (code if width else ref) in absent:
                output.append(None)
                continue
            if not order:
                value = ref + code
            elif seen < order:
                value = initial[seen]
            elif order == 1:
                value = last + ref + code + min_diff
            else:
                value = 2 * last - before + ref + code + min_diff
            before, last, seen = last, value, seen + 1
            output.append(value)
    if len(output) < count:
        raise GribError(f"Decoded {len(output)} values; expected {count}")
    return output[:count]


def _scaling(template: bytes) -> tuple[float, float, float]:
    return (_f32(template, 11), 2.0 ** _signed_magnitude(template, 15, 2),
            10.0 ** -_signed_magnitude(template, 17, 2))


def _decode_complex_spatial(template: bytes, payload: bytes, count: int) -> list[float]:
    reference, scale2, scale10 = _scaling(template)
    return [float("nan") if code is None else (reference + code * scale2) * scale10
            for code in _complex_codes_python(template, payload, count)]


def _simple_codes_numpy(template: bytes, payload: bytes, count: int):
    bits = template[19]
    if bits == 0:
        return np.zeros(count, dtype=np.int64)
    if bits > 56:
        raise UnsupportedGribError("Packed values wider than 56 bits are unsupported")
    if len(payload) * 8 < count * bits:
        raise GribError("Packed data ended unexpectedly")
    if bits in (8, 16, 32):
        return np.frombuffer(payload, dtype=f">u{bits // 8}", count=count).astype(np.int64)
    return _unpack_bits(payload, np.arange(count, dtype=np.int64) * bits, np.int64(bits))


def _field_codes(section5: bytes, section6: bytes | None, section7: bytes, point_count: int):
    """(integers, missing mask or None, reference, binary scale, decimal scale)."""
    count, payload = _u(section5, 5, 4), section7[5:]
    if _u(section5, 9, 2) in (2, 3):
        codes, missing = _complex_codes_numpy(section5, payload, count)
    else:
        codes, missing = _simple_codes_numpy(section5, payload, count), None
    if section6 and section6[5] != 255:
        present = np.unpackbits(np.frombuffer(section6, dtype=np.uint8, offset=6), count=point_count).astype(bool)
        used = min(int(present.sum()), count)
        where = np.flatnonzero(present)[:used]
        full, absent = np.zeros(point_count, dtype=np.int64), np.ones(point_count, dtype=bool)
        full[where] = codes[:used]
        absent[where] = False if missing is None else missing[:used]
        codes, missing = full, absent
    return (codes, missing, *_scaling(section5))


def _apply_bitmap(values: list[float], section6: bytes | None, point_count: int) -> list[float]:
    if not section6 or section6[5] == 255:
        return values
    if section6[5] != 0:
        raise UnsupportedGribError(f"Predefined bitmap {section6[5]} is unsupported")
    reader, output, cursor = BitReader(section6[6:]), [], 0
    for _ in range(point_count):
        if reader.read(1):
            output.append(values[cursor] if cursor < len(values) else float("nan")); cursor += 1
        else:
            output.append(float("nan"))
    return output


def _check_supported(section5: bytes, section6: bytes | None) -> None:
    """Raise the reason a field cannot be decoded, from its headers alone."""
    template = _u(section5, 9, 2)
    if template not in (0, 2, 3, 4):
        raise UnsupportedGribError(f"Data representation template 5.{template} is unsupported")
    if template == 3 and section5[47] not in (1, 2):
        raise UnsupportedGribError(f"Spatial differencing order {section5[47]} is unsupported")
    if template == 4 and section5[11] != 1:
        raise UnsupportedGribError(f"IEEE precision code {section5[11]} is unsupported")
    if section6 and section6[5] not in (0, 255):
        raise UnsupportedGribError(f"Predefined bitmap {section6[5]} is unsupported")


def _decode_field(section5: bytes, section6: bytes | None, section7: bytes, point_count: int) -> tuple[int, array]:
    value_count, template_number = _u(section5, 5, 4), _u(section5, 9, 2)
    _check_supported(section5, section6)
    if np is not None and template_number in (0, 2, 3):
        codes, missing, reference, scale2, scale10 = _field_codes(section5, section6, section7, point_count)
        values = ((reference + codes * scale2) * scale10).astype(np.float32)
        if missing is not None:
            values[missing] = np.nan
        return template_number, values
    payload = section7[5:]
    if template_number == 0:
        values = _decode_simple(section5, payload, value_count)
    elif template_number in (2, 3):
        values = _decode_complex_spatial(section5, payload, value_count)
    else:
        values = _decode_ieee(section5, payload, value_count)
    # A packed float32 array preserves source precision at four bytes per value.
    return template_number, array("f", _apply_bitmap(values, section6, point_count))


def inspect_file(path: str | Path) -> GribFile:
    """Read the inventory of a GRIB2 file; values are decoded when first used."""
    path = Path(path)
    with path.open("rb") as handle:
        info = os.fstat(handle.fileno())
        if not info.st_size:
            raise GribError("The file is empty")
        with mmap.mmap(handle.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return _inspect_data(path, data, (info.st_size, info.st_mtime_ns))


def _inspect_data(path: Path, data, stamp: tuple[int, int]) -> GribFile:
    if data[:8] == b"grbenc01":
        raise GribError(
            "Expedition encrypted GRIB package (grbenc01) detected. Expedition does not "
            "publish the decryption format; export/save the UKV forecast as standard "
            "GRIB2 beside this file and Nightjar will import it without changing the source."
        )
    marker = data.find(b"GRIB")
    if marker < 0 or len(data) < marker + 16 or data[marker + 7] != 2:
        prefix = data[:8].decode("ascii", errors="replace")
        raise GribError(f"Not a standard GRIB2 file (first bytes: {prefix!r})")
    fields: list[Field] = []
    centres: list[int] = []
    references: list[datetime] = []
    warnings: list[str] = []
    offset = marker
    while offset >= 0 and offset + 16 <= len(data):
        message_length = _u(data, offset + 8, 8)
        if message_length < 20 or offset + message_length > len(data):
            raise GribError(f"Truncated GRIB2 message at byte {offset}")
        discipline = data[offset + 6]
        pos, end = offset + 16, offset + message_length - 4
        reference = None
        centre = 0
        grid = None
        product = section5 = section6 = None
        while pos < end:
            length = _u(data, pos, 4)
            if length < 5 or pos + length > end:
                raise GribError(f"Invalid section at byte {pos}")
            number = data[pos + 4]
            # Section 7 holds the packed values and is only read when needed.
            section = b"" if number == 7 else data[pos:pos + length]
            if number == 1:
                centre = _u(section, 5, 2); centres.append(centre)
                reference = datetime(_u(section, 12, 2), section[14], section[15], section[16], section[17], section[18], tzinfo=timezone.utc)
                references.append(reference)
            elif number == 3:
                grid = _parse_grid(section)
            elif number == 4:
                product = section
            elif number == 5:
                section5 = section
            elif number == 6:
                section6, bitmap_at = section[:6], (pos, length)
            elif number == 7 and all(x is not None for x in (reference, grid, product, section5)):
                category, parameter = product[9], product[10]
                name, units = _parameter(discipline, category, parameter)
                try:
                    delta = _time_delta(product[17], _u(product, 18, 4))
                except Exception:
                    delta = timedelta(0)
                level_type = product[22] if len(product) > 27 else 255
                level_value = _scaled_surface(product[23], _u(product, 24, 4)) if len(product) > 27 else None
                template_number = _u(section5, 9, 2)
                try:
                    _check_supported(section5, section6)
                    values = LazyValues(grid.point_count, SourceField(
                        str(path), stamp, section5, bitmap_at if section6 and section6[5] == 0 else None,
                        (pos, length), grid.point_count))
                    decode_error = None
                except Exception as exc:
                    values, decode_error = None, str(exc)
                    warning = f"{name} at {(reference + delta).isoformat()}: {decode_error}"
                    if warning not in warnings:
                        warnings.append(warning)
                fields.append(Field(discipline, category, parameter, name, units, reference,
                                    reference + delta, delta.total_seconds() / 3600,
                                    level_type, level_value, grid, template_number, values, decode_error))
                product = section5 = section6 = None
            pos += length
        if data[end:end + 4] != b"7777":
            raise GribError(f"GRIB2 message at byte {offset} has no 7777 terminator")
        offset = data.find(b"GRIB", offset + message_length)
        if offset < 0:
            break
    if not fields:
        raise GribError("No GRIB2 fields were found")
    centre = centres[0] if centres else 0
    lower_name = path.name.lower()
    if centre == 74 and ("ukv" in lower_name or "um_uk" in lower_name):
        model = "UKV"
    elif centre == 84:
        model = "MFWAM-AROME" if "mfwam" in lower_name else ("AROME" if "arome" in lower_name else "ARPEGE")
    elif centre == 78:
        model = "ICON-EU" if "icon_eu" in lower_name else "ICON-D2"
    else:
        model = ("Copernicus IBI" if centre == 255 and "myocean_ibi" in lower_name else
                 {85: "AROME", 74: "UK Met Office", 98: "ECMWF",
                  512: "Copernicus NWS"}.get(centre, f"Centre {centre}"))
    return GribFile(path, centre, model, min(references), fields, warnings)
