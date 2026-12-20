"""Small, dependency-free GRIB2 reader for the milestone-one file set.

The decoder deliberately supports a bounded subset: edition 2, regular latitude/
longitude grids (template 3.0), simple packing (5.0), complex packing with spatial
differencing (5.3), and IEEE float data (5.4). Unsupported fields remain visible
in the inventory with a precise reason; they never crash the process.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from array import array
import math
import struct
from pathlib import Path
from typing import Iterable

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
    values: list[float] | array | None = None
    decode_error: str | None = None

    def value_at(self, lat: float, lon: float) -> float | None:
        if self.values is None:
            return None
        best_index, best_distance = None, float("inf")
        for index, (plat, plon) in enumerate(self.grid.coordinates()):
            if index >= len(self.values):
                break
            distance = (plat - lat) ** 2 + ((plon - lon) * math.cos(math.radians(lat))) ** 2
            if distance < best_distance:
                best_index, best_distance = index, distance
        if best_index is None:
            return None
        value = self.values[best_index]
        return None if math.isnan(value) else value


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
            values = zip(u_field.values or [], v_field.values or [])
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
        preferred = {"Wind gust": 0, "Significant wave height": 1,
                     "Mean wave period": 2, "Temperature": 3,
                     "Mean sea-level pressure": 4, "Pressure": 5}
        field = min(fields, key=lambda item: (preferred.get(item.name, 99), item.name))
        stride = max(1, math.ceil(field.grid.point_count / max(1, max_points)))
        points = []
        plotted_values = []
        for index, ((lat, lon), value) in enumerate(zip(field.grid.coordinates(), field.values or [])):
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


def _decode_complex_spatial(template: bytes, payload: bytes, count: int) -> list[float]:
    reference = _f32(template, 11)
    binary, decimal = _signed_magnitude(template, 15, 2), _signed_magnitude(template, 17, 2)
    group_ref_bits = template[19]
    missing_mode = template[22]
    groups = _u(template, 31, 4)
    width_ref, width_bits = template[35], template[36]
    length_ref, length_inc = _u(template, 37, 4), template[41]
    last_length, length_bits = _u(template, 42, 4), template[46]
    order, descriptor_bytes = template[47], template[48]
    if order not in (1, 2):
        raise UnsupportedGribError(f"Spatial differencing order {order} is unsupported")
    descriptor_count = order + 1
    if len(payload) < descriptor_count * descriptor_bytes:
        raise GribError("Spatial differencing descriptors are missing")
    descriptors = [_signed_magnitude(payload, i * descriptor_bytes, descriptor_bytes) for i in range(descriptor_count)]
    initial, min_diff = descriptors[:-1], descriptors[-1]
    reader = BitReader(payload[descriptor_count * descriptor_bytes:])
    group_refs = [reader.read(group_ref_bits) for _ in range(groups)]
    reader.align_byte()
    widths = [width_ref + reader.read(width_bits) for _ in range(groups)]
    reader.align_byte()
    lengths = [length_ref + reader.read(length_bits) * length_inc for _ in range(groups)]
    reader.align_byte()
    if lengths:
        lengths[-1] = last_length
    residuals: list[int | None] = []
    for group_index, (group_ref, width, length) in enumerate(zip(group_refs, widths, lengths)):
        max_code = (1 << width) - 1 if width else -1
        for _ in range(length):
            code = reader.read(width)
            if missing_mode and width and code == max_code:
                residuals.append(None)
            else:
                residuals.append(group_ref + code)
    reconstructed: list[float] = [float(v) for v in initial]
    for residual in residuals:
        if len(reconstructed) >= count:
            break
        if residual is None:
            reconstructed.append(float("nan"))
        elif order == 1:
            previous = reconstructed[-1]
            reconstructed.append(float("nan") if math.isnan(previous) else previous + residual + min_diff)
        else:
            a, b = reconstructed[-2], reconstructed[-1]
            reconstructed.append(float("nan") if math.isnan(a) or math.isnan(b) else 2 * b - a + residual + min_diff)
    if len(reconstructed) < count:
        raise GribError(f"Decoded {len(reconstructed)} values; expected {count}")
    scale2, scale10 = 2 ** binary, 10 ** -decimal
    return [v if math.isnan(v) else (reference + v * scale2) * scale10 for v in reconstructed[:count]]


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


def _decode_field(section5: bytes, section6: bytes | None, section7: bytes, point_count: int) -> tuple[int, array]:
    value_count, template_number = _u(section5, 5, 4), _u(section5, 9, 2)
    payload = section7[5:]
    if template_number == 0:
        values = _decode_simple(section5, payload, value_count)
    elif template_number == 3:
        values = _decode_complex_spatial(section5, payload, value_count)
    elif template_number == 4:
        values = _decode_ieee(section5, payload, value_count)
    else:
        raise UnsupportedGribError(f"Data representation template 5.{template_number} is unsupported")
    # Python float objects in nested lists dominate memory on multi-file loads.
    # A packed float32 array preserves source precision while using four bytes per
    # value and remains pickle-compatible for the persistent decoded cache.
    return template_number, array("f", _apply_bitmap(values, section6, point_count))


def inspect_file(path: str | Path) -> GribFile:
    path = Path(path)
    data = path.read_bytes()
    if data.startswith(b"grbenc01"):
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
            section = data[pos:pos + length]
            number = section[4]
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
                section6 = section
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
                    template_number, values = _decode_field(section5, section6, section, grid.point_count)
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
