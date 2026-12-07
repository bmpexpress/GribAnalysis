"""Read-only Expedition sparse CSV inspection.

This module does not watch or open a live Expedition file. It exists solely to
verify the supplied copy's format. Live integration remains behind its approval gate.
"""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
import csv
import math


def excel_serial_to_datetime(value: str) -> datetime:
    return datetime(1899, 12, 30, tzinfo=timezone.utc) + timedelta(days=float(value))


def _towards_vector(speed: float, direction_deg: float) -> tuple[float, float]:
    """Return east/north components for a vector travelling *towards* direction."""
    angle = math.radians(direction_deg)
    return speed * math.sin(angle), speed * math.cos(angle)


def _wind_from_vector(speed: float, direction_deg: float) -> tuple[float, float]:
    east, north = _towards_vector(speed, direction_deg)
    return -east, -north


def _vector_to_wind_from(east: float, north: float) -> tuple[float, float]:
    speed = math.hypot(east, north)
    direction = (math.degrees(math.atan2(-east, -north)) + 360) % 360
    return speed, direction


def derive_ground_relative_wind(values: dict[str, float | None]) -> dict:
    """Derive ground-relative wind only when a complete logged vector case exists.

    Preferred method uses apparent wind plus true heading and GPS ground velocity.
    A second valid method adds logged current set/drift to logged true wind.  The
    response carries the assumptions and missing input names so the UI never
    presents an inferred value without its basis.
    """
    apparent_required = ("aws", "awa", "hdg", "sog", "cog")
    if all(values.get(name) is not None for name in apparent_required):
        # Expedition AWA is treated as signed degrees from the bow, positive to
        # starboard. HDG and COG are assumed true-north directions; speeds are kn.
        apparent_from = (float(values["hdg"]) + float(values["awa"])) % 360
        air_east, air_north = _wind_from_vector(float(values["aws"]), apparent_from)
        boat_east, boat_north = _towards_vector(float(values["sog"]), float(values["cog"]))
        speed, direction = _vector_to_wind_from(air_east + boat_east, air_north + boat_north)
        return {"available": True, "method": "apparent_plus_ground_velocity",
                "speed_kn": round(speed, 3), "direction_deg": round(direction, 2),
                "missing_inputs": [], "assumptions": [
                    "AWS and SOG are knots", "AWA is signed from bow, starboard positive",
                    "HDG and COG are true-north degrees", "wind direction is wind-from"]}

    current_required = ("tws", "twd", "set", "drift")
    if all(values.get(name) is not None for name in current_required):
        wind_east, wind_north = _wind_from_vector(float(values["tws"]), float(values["twd"]))
        current_east, current_north = _towards_vector(float(values["drift"]), float(values["set"]))
        speed, direction = _vector_to_wind_from(wind_east + current_east, wind_north + current_north)
        return {"available": True, "method": "true_wind_plus_current",
                "speed_kn": round(speed, 3), "direction_deg": round(direction, 2),
                "missing_inputs": [], "assumptions": [
                    "TWS and drift are knots", "TWD is true-north wind-from",
                    "set is true-north direction towards which current flows"]}

    missing_apparent = [name.upper() for name in apparent_required if values.get(name) is None]
    missing_current = [name.upper() for name in current_required if values.get(name) is None]
    missing = missing_apparent if len(missing_apparent) <= len(missing_current) else missing_current
    return {"available": False, "method": None, "speed_kn": None,
            "direction_deg": None, "missing_inputs": missing,
            "assumptions": []}


def inspect_expedition_copy(path: str | Path, max_records: int | None = None) -> dict:
    path = Path(path)
    before = path.stat()
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        names = next(rows); identifiers = next(rows); version = next(rows)[0]
        id_to_name = {field_id: name for name, field_id in zip(names[1:], identifiers[1:])}
        records = 0; first_time = last_time = None; seen: set[str] = set()
        for row in rows:
            if not row:
                continue
            records += 1
            pairs = dict(zip(row[0::2], row[1::2]))
            seen.update(key for key in pairs if not key.startswith("!"))
            if "0" in pairs:
                when = excel_serial_to_datetime(pairs["0"])
                first_time = first_time or when; last_time = when
            if max_records and records >= max_records:
                break
    after = path.stat()
    return {"version": version.lstrip("!"), "records_scanned": records,
            "first_utc": first_time.isoformat() if first_time else None,
            "last_utc": last_time.isoformat() if last_time else None,
            "available_fields": sorted({id_to_name.get(i, i) for i in seen}),
            "source_unchanged": (before.st_size, before.st_mtime_ns) ==
                                (after.st_size, after.st_mtime_ns)}
