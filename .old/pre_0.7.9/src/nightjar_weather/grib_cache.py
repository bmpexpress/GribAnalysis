"""Compact store of decoded GRIB fields, one file per forecast.

Values are kept as the 16-bit integers of the original packing plus their scale,
so nothing is lost and the file stays close to the size of the source.  Each field
is a separate compressed block that can be read on its own.
"""
from __future__ import annotations

from array import array
from concurrent.futures import ThreadPoolExecutor
from dataclasses import fields as dataclass_fields
from datetime import datetime
from itertools import accumulate
import json
import os
from pathlib import Path
import struct
import sys
from typing import Callable, Iterable
import zlib

from .grib2 import Field, Grid, GribError, GribFile, LazyValues, SourceUnavailable, np

SCHEMA = 4
MAGIC = b"NJWX0004"
MISSING = 0xFFFF
GRID_KEYS = [item.name for item in dataclass_fields(Grid)]


def cache_path(folder: Path, fingerprint: str) -> Path:
    return folder / f"v{SCHEMA}-{fingerprint}.njwx"


def _swap(values: array) -> array:
    """Blocks are little-endian on every platform."""
    if sys.byteorder == "big":
        values.byteswap()
    return values


def _shuffle(raw: bytes, size: int) -> bytes:
    return b"".join(raw[start::size] for start in range(size))


def _unshuffle(raw: bytes, size: int) -> bytes:
    count = len(raw) // size
    output = bytearray(len(raw))
    for start in range(size):
        output[start::size] = raw[start * count:(start + 1) * count]
    return bytes(output)


def _encode(field: Field) -> tuple[bytes, dict]:
    codes = field.values.codes() if isinstance(field.values, LazyValues) else None
    if codes is not None:
        integers, missing, reference, scale2, scale10 = codes
        valid = integers if missing is None else integers[~missing]
        low = int(valid.min()) if valid.size else 0
        if not valid.size or int(valid.max()) - low < MISSING:
            packed = integers - low
            if missing is not None:
                packed[missing] = MISSING
            packed = packed.astype("<u2")
            delta = np.diff(packed, prepend=packed[:1] * 0)
            return (zlib.compress(_shuffle(delta.astype("<u2").tobytes(), 2), 1),
                    {"kind": "u2", "low": low, "reference": reference,
                     "scale2": scale2, "scale10": scale10})
    values = field.values.load() if isinstance(field.values, LazyValues) else field.values
    raw = (np.asarray(values, dtype="<f4").tobytes() if np is not None
           else _swap(array("f", values)).tobytes())
    return zlib.compress(_shuffle(raw, 4), 1), {"kind": "f4"}


class CachedField:
    """Loads one field from a cache file."""
    __slots__ = ("path", "entry")

    def __init__(self, path: Path, entry: dict):
        self.path, self.entry = path, entry

    def __call__(self):
        entry = self.entry
        try:
            with open(self.path, "rb") as handle:
                handle.seek(entry["at"])
                raw = zlib.decompress(handle.read(entry["size"]))
        except (OSError, zlib.error) as exc:
            raise SourceUnavailable(f"Decoded cache could not be read: {exc}") from exc
        if entry["kind"] == "f4":
            raw = _unshuffle(raw, 4)
            if np is not None:
                return np.frombuffer(raw, dtype="<f4")
            values = array("f"); values.frombytes(raw)
            return _swap(values)
        low, reference = entry["low"], entry["reference"]
        scale2, scale10 = entry["scale2"], entry["scale10"]
        raw = _unshuffle(raw, 2)
        if np is not None:
            packed = np.cumsum(np.frombuffer(raw, dtype="<u2"), dtype=np.uint16)
            values = ((reference + (packed.astype(np.int64) + low) * scale2) * scale10).astype(np.float32)
            values[packed == MISSING] = np.nan
            return values
        delta = array("H"); delta.frombytes(raw)
        nan = float("nan")
        return array("f", (nan if code == MISSING else (reference + (code + low) * scale2) * scale10
                           for code in accumulate(_swap(delta), lambda a, b: (a + b) & 0xFFFF)))


def write(item: GribFile, path: Path, points: Iterable[tuple[float, float]] = (),
          progress: Callable[[int, int], None] | None = None) -> None:
    """Decode every field once and store it, with the values at ``points``."""
    points = list(points)

    def work(field: Field):
        if field.values is None:
            return None
        for lat, lon in points:
            extent = field.grid.extent
            if extent and extent[0] <= lon <= extent[2] and extent[1] <= lat <= extent[3]:
                field.value_at(lat, lon)
        if field.values is None:
            return None
        try:
            return _encode(field)
        except SourceUnavailable:
            raise
        except GribError as exc:
            field.values, field.decode_error = None, str(exc)
            return None
        finally:
            if isinstance(field.values, LazyValues):
                field.values.release()

    grids: list[list] = []
    entries = []
    temporary = path.with_suffix(".tmp")
    try:
        # Only a few fields are held at once.  Without NumPy decoding cannot run
        # in parallel, so a single worker leaves the interface responsive.
        with temporary.open("wb") as handle, \
                ThreadPoolExecutor(max_workers=min(4, os.cpu_count() or 1) if np is not None else 1) as pool:
            handle.write(MAGIC + bytes(8))
            for start in range(0, len(item.fields), 8):
                batch = item.fields[start:start + 8]
                for field, encoded in zip(batch, pool.map(work, batch)):
                    grid = [getattr(field.grid, key) for key in GRID_KEYS]
                    if grid not in grids:
                        grids.append(grid)
                    entry = {"code": [field.discipline, field.category, field.parameter],
                             "name": field.name, "units": field.units,
                             "reference": field.reference_time.isoformat(),
                             "valid": field.valid_time.isoformat(), "hours": field.forecast_hours,
                             "level": [field.level_type, field.level_value],
                             "grid": grids.index(grid), "template": field.data_template,
                             "error": field.decode_error,
                             "samples": [[key, value] for key, value in list(field.samples.items())]}
                    if encoded:
                        blob, packing = encoded
                        entry["data"] = {"at": handle.tell(), "size": len(blob),
                                         "count": len(field.values), **packing}
                        handle.write(blob)
                    entries.append(entry)
                if progress:
                    progress(min(start + 8, len(item.fields)), len(item.fields))
            at = handle.tell()
            handle.write(zlib.compress(json.dumps(
                {"centre": item.centre, "model": item.model, "warnings": item.warnings,
                 "reference": item.reference_time.isoformat(), "grids": grids,
                 "fields": entries}).encode("utf-8")))
            handle.seek(len(MAGIC)); handle.write(struct.pack("<Q", at))
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read(path: Path, source: Path) -> GribFile:
    """Open a cached forecast; ``source`` is the name shown to the user."""
    with path.open("rb") as handle:
        header = handle.read(16)
        if len(header) < 16 or header[:8] != MAGIC:
            raise GribError("Decoded cache is not in the current format")
        handle.seek(struct.unpack("<Q", header[8:])[0])
        try:
            index = json.loads(zlib.decompress(handle.read()))
        except (zlib.error, ValueError) as exc:
            raise GribError("Decoded cache is damaged") from exc
    grids = [Grid(**dict(zip(GRID_KEYS, values))) for values in index["grids"]]
    fields = []
    for entry in index["fields"]:
        data = entry.get("data")
        fields.append(Field(
            *entry["code"], entry["name"], entry["units"],
            datetime.fromisoformat(entry["reference"]), datetime.fromisoformat(entry["valid"]),
            entry["hours"], *entry["level"], grids[entry["grid"]], entry["template"],
            LazyValues(data["count"], CachedField(path, data)) if data else None, entry["error"],
            {key: value for key, value in entry["samples"]}))
    return GribFile(source, index["centre"], index["model"],
                    datetime.fromisoformat(index["reference"]), fields, index["warnings"])


def attach(item: GribFile, path: Path) -> None:
    """Point an already loaded forecast at its finished cache file."""
    cached = read(path, item.path)
    for current, stored in zip(item.fields, cached.fields):
        if isinstance(current.values, LazyValues):
            current.values.release()
        current.values, current.decode_error = stored.values, stored.decode_error


def is_cached(item) -> bool:
    """True when no field still depends on the original file."""
    return not any(isinstance(field.values, LazyValues) and
                   not isinstance(field.values._loader, CachedField)
                   for field in getattr(item, "fields", []) if hasattr(field, "values"))
