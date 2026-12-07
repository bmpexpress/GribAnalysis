"""Minimal BSB/KAP reader used for external offline analysis basemaps.

The original chart files stay in the user-selected folder.  Nightjar reads their
calibration and palette in place and creates a derived PNG in the local state
cache so a normal browser canvas can display them without native libraries.
"""
from __future__ import annotations

from dataclasses import dataclass
import binascii
import hashlib
import math
from pathlib import Path
import re
import struct
import time
import zlib


class KapError(ValueError):
    """Raised when a KAP chart cannot be safely parsed or decoded."""


@dataclass(frozen=True, slots=True)
class KapChart:
    path: Path
    width: int
    height: int
    bounds: tuple[float, float, float, float]
    projection: str
    scale: int | None
    depth: int
    palette: dict[int, tuple[int, int, int]]
    binary_offset: int
    title: str

    def public_dict(self) -> dict:
        return {
            "format": "KAP",
            "width": self.width,
            "height": self.height,
            "bounds": list(self.bounds),
            "projection": self.projection,
            "scale": self.scale,
            "title": self.title,
            "attribution": "OpenStreetMap / OpenSeaMap · ODbL data · CC BY-SA 2.0 chart tiles",
        }


def _read_header(path: Path, limit: int = 256 * 1024) -> tuple[bytes, int, int]:
    with path.open("rb") as handle:
        data = handle.read(limit)
    marker = data.find(b"\x1a\x00")
    if marker < 0:
        raise KapError("KAP header terminator was not found")
    if marker + 2 >= len(data):
        raise KapError("KAP binary image depth is missing")
    return data[:marker], marker + 3, data[marker + 2]


def inspect_kap(path: str | Path) -> KapChart:
    path = Path(path)
    header, binary_offset, binary_depth = _read_header(path)
    text = header.decode("latin-1", "replace")
    ra = re.search(r"(?:^|,)RA=(\d+),(\d+)", text, re.MULTILINE)
    if not ra:
        raise KapError("KAP raster dimensions (RA) are missing")
    width, height = int(ra.group(1)), int(ra.group(2))
    if not (0 < width <= 32768 and 0 < height <= 32768):
        raise KapError(f"KAP raster dimensions are unsafe: {width} x {height}")
    projection_match = re.search(r"(?:^|,)PR=([^,\r\n]+)", text, re.MULTILINE)
    projection = (projection_match.group(1).strip().upper() if projection_match else "")
    if projection not in ("MERCATOR", "LAT/LON", "EQUIRECTANGULAR"):
        raise KapError(f"KAP projection {projection or 'UNKNOWN'} is unsupported")
    scale_match = re.search(r"(?:^|[/,])SC=(\d+)", text, re.MULTILINE)
    scale = int(scale_match.group(1)) if scale_match else None
    ifm = re.search(r"^IFM/(\d+)\s*$", text, re.MULTILINE)
    depth = int(ifm.group(1)) if ifm else binary_depth
    if binary_depth != depth or not 1 <= depth <= 8:
        raise KapError(f"KAP palette depth is inconsistent: header {depth}, binary {binary_depth}")
    refs = []
    for match in re.finditer(
        r"^REF/\d+,(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?),"
        r"(-?\d+(?:\.\d+)?),(-?\d+(?:\.\d+)?)\s*$",
        text,
        re.MULTILINE,
    ):
        refs.append(tuple(float(match.group(index)) for index in range(1, 5)))
    if len(refs) < 2:
        raise KapError("KAP calibration reference points are missing")
    lats = [item[2] for item in refs]
    lons = [item[3] for item in refs]
    bounds = (min(lons), min(lats), max(lons), max(lats))
    if not (-180 <= bounds[0] < bounds[2] <= 180 and -90 <= bounds[1] < bounds[3] <= 90):
        raise KapError("KAP geographic bounds are invalid")
    palette: dict[int, tuple[int, int, int]] = {}
    for match in re.finditer(r"^RGB/(\d+),(\d+),(\d+),(\d+)\s*$", text, re.MULTILINE):
        index, red, green, blue = (int(match.group(i)) for i in range(1, 5))
        if 0 <= index <= 255 and all(0 <= value <= 255 for value in (red, green, blue)):
            palette[index] = (red, green, blue)
    if not palette:
        raise KapError("KAP RGB palette is missing")
    title_match = re.search(r"^BSB/NA=([^,\r\n]+)", text, re.MULTILINE)
    title = title_match.group(1).strip() if title_match else path.stem
    return KapChart(path, width, height, bounds, projection.lower(), scale, depth,
                    palette, binary_offset, title)


def _varint(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    while True:
        if position >= len(data):
            raise KapError("KAP run-length data ended unexpectedly")
        byte = data[position]
        position += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, position


def _decode_rows(chart: KapChart, data: bytes):
    position = chart.binary_offset
    decoded = 0
    count_mask = (1 << (7 - chart.depth)) - 1
    while decoded < chart.height:
        row_number, position = _varint(data, position)
        if row_number >= chart.height:
            raise KapError(f"KAP row number {row_number} exceeds declared height")
        row = bytearray()
        while True:
            if position >= len(data):
                raise KapError("KAP row ended unexpectedly")
            first = data[position]
            position += 1
            if first == 0:
                break
            colour = (first & 0x7F) >> (7 - chart.depth)
            run_length = first & count_mask
            continuation = first
            while continuation & 0x80:
                if position >= len(data):
                    raise KapError("KAP run length ended unexpectedly")
                continuation = data[position]
                position += 1
                run_length = (run_length << 7) | (continuation & 0x7F)
            run_length += 1
            if len(row) + run_length > chart.width:
                raise KapError(f"KAP row {row_number} exceeds declared width")
            row.extend(bytes((colour,)) * run_length)
        if len(row) != chart.width:
            raise KapError(f"KAP row {row_number} decoded to {len(row)} pixels; expected {chart.width}")
        while decoded < row_number:
            yield bytes(chart.width)
            decoded += 1
        yield bytes(row)
        decoded += 1
    while decoded < chart.height:
        yield bytes(chart.width)
        decoded += 1


def _chunk(name: bytes, payload: bytes) -> bytes:
    return struct.pack(">I", len(payload)) + name + payload + struct.pack(">I", binascii.crc32(name + payload) & 0xFFFFFFFF)


def decode_kap_png(path: str | Path) -> tuple[KapChart, bytes]:
    """Decode a calibrated BSB/KAP image into an indexed PNG."""
    chart = inspect_kap(path)
    data = chart.path.read_bytes()
    palette = bytearray()
    for index in range(256):
        palette.extend(chart.palette.get(index, (255, 255, 255)))
    compressor = zlib.compressobj(level=6)
    image = bytearray()
    row_count = 0
    for row in _decode_rows(chart, data):
        image.extend(compressor.compress(b"\x00" + row))
        row_count += 1
    if row_count != chart.height:
        raise KapError(f"KAP decoded {row_count} rows; expected {chart.height}")
    image.extend(compressor.flush())
    ihdr = struct.pack(">IIBBBBB", chart.width, chart.height, 8, 3, 0, 0, 0)
    png = b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + _chunk(b"PLTE", bytes(palette)) + _chunk(b"IDAT", bytes(image)) + _chunk(b"IEND", b"")
    return chart, png


def cached_png(path: str | Path, cache_dir: str | Path) -> tuple[KapChart, Path]:
    """Return a deterministic local-state PNG cache for an external KAP chart."""
    source = Path(path).resolve()
    stat = source.stat()
    fingerprint = hashlib.sha256(
        f"{source}|{stat.st_size}|{stat.st_mtime_ns}".encode("utf-8")
    ).hexdigest()[:24]
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    destination = cache_dir / f"{fingerprint}.png"
    chart = inspect_kap(source)
    if not destination.exists():
        _, payload = decode_kap_png(source)
        temporary = destination.with_suffix(".tmp")
        temporary.write_bytes(payload)
        last = None
        for attempt in range(6):
            try:
                temporary.replace(destination)
                last = None
                break
            except PermissionError as exc:
                last = exc
                time.sleep(.08 * (attempt + 1))
        if last is not None:
            temporary.unlink(missing_ok=True)
            raise last
    return chart, destination
