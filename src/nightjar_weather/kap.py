"""Minimal BSB/KAP reader used for external offline analysis basemaps.

The original chart files stay in the user-selected folder.  Nightjar reads their
calibration and palette in place and creates a derived PNG in the local state
cache so a normal browser canvas can display them without native libraries.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass
import binascii
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import threading
import time
import zlib

try:
    import numpy as np
except ImportError:  # Tiles are then thinned instead of averaged.
    np = None

TILE_SIZE = 512
_TILE_MAGIC = b"NJTILE01"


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

    @property
    def levels(self) -> int:
        """Halvings until the whole chart fits in one tile, counting full size."""
        return 1 + max(0, math.ceil(math.log2(max(self.width, self.height) / TILE_SIZE)))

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


def _png(width: int, height: int, colour_type: int, rows: bytes, palette: bytes = b"") -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, colour_type, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + _chunk(b"IHDR", ihdr) + (_chunk(b"PLTE", palette) if palette else b"") +
            _chunk(b"IDAT", zlib.compress(rows, 3)) + _chunk(b"IEND", b""))


def _source_key(source: Path) -> str:
    stat = source.stat()
    return hashlib.sha256(f"{source}|{stat.st_size}|{stat.st_mtime_ns}".encode("utf-8")).hexdigest()[:24]


def _replace(temporary: Path, destination: Path) -> None:
    """Windows can briefly refuse to replace a file that a scanner has open."""
    for attempt in range(6):
        try:
            temporary.replace(destination)
            return
        except PermissionError:
            if attempt == 5:
                temporary.unlink(missing_ok=True)
                raise
            time.sleep(.08 * (attempt + 1))


class ChartTiles:
    """Reads single PNG tiles from a chart's tile file."""

    def __init__(self, path: Path):
        self.path = path
        with path.open("rb") as handle:
            if handle.read(8) != _TILE_MAGIC:
                raise KapError("Chart tile file is not valid")
            handle.seek(-8, 2)
            handle.seek(struct.unpack(">Q", handle.read(8))[0])
            self.index = json.loads(handle.read()[:-8])

    def read(self, level: int, x: int, y: int) -> bytes:
        entry = self.index.get(f"{level}/{x}/{y}")
        if entry is None:
            raise KapError("Chart tile does not exist")
        with self.path.open("rb") as handle:
            handle.seek(entry[0])
            return handle.read(entry[1])


def _averaged_levels(chart: KapChart, data: bytes, emit) -> None:
    """Emit every level, each pixel being the mean of four in the level below."""
    colours = np.full((256, 3), 255, np.uint8)
    for index, colour in chart.palette.items():
        colours[index] = colour
    palette = colours.tobytes()
    waiting: dict[int, list] = {}  # Rows of a level that do not yet fill a row of tiles.
    tile_rows: dict[int, int] = {}

    def add(level: int, band, last: bool) -> None:
        held = waiting.setdefault(level, [])
        if len(band):
            held.append(band)
        while sum(map(len, held)) >= TILE_SIZE or (last and held):
            rows = np.concatenate(held) if len(held) > 1 else held[0]
            held[:] = [rows[TILE_SIZE:]] if len(rows) > TILE_SIZE else []
            rows = rows[:TILE_SIZE]
            y = tile_rows.get(level, 0)
            tile_rows[level] = y + 1
            for x in range(math.ceil(rows.shape[1] / TILE_SIZE)):
                part = rows[:, x * TILE_SIZE:(x + 1) * TILE_SIZE]
                height, width = part.shape[:2]
                lines = np.zeros((height, 1 + part[0].size), np.uint8)
                lines[:, 1:] = part.reshape(height, -1)
                emit(level, x, y, _png(width, height, 2 if level else 3, lines.tobytes(), b"" if level else palette))
            if level < chart.levels - 1:
                pixels = rows if level else colours[rows]
                pixels = np.pad(pixels, ((0, height % 2), (0, rows.shape[1] % 2), (0, 0)), mode="edge").astype(np.uint16)
                add(level + 1, ((pixels[::2, ::2] + pixels[1::2, ::2] + pixels[::2, 1::2] +
                                 pixels[1::2, 1::2] + 2) // 4).astype(np.uint8), False)
        if last and level < chart.levels - 1:
            add(level + 1, (), True)

    band = []
    for row in _decode_rows(chart, data):
        band.append(row)
        if len(band) == TILE_SIZE:
            add(0, np.frombuffer(b"".join(band), np.uint8).reshape(len(band), -1), False)
            band = []
    add(0, np.frombuffer(b"".join(band), np.uint8).reshape(len(band), chart.width) if band else (), True)


def _thinned_levels(chart: KapChart, data: bytes, emit) -> None:
    """Emit the same tiles without NumPy, by leaving out rows and columns."""
    palette = b"".join(bytes(chart.palette.get(index, (255, 255, 255))) for index in range(256))
    bands: list[list[bytes]] = [[] for _ in range(chart.levels)]
    tile_rows = [0] * chart.levels

    def flush(level: int) -> None:
        rows, bands[level] = bands[level], []
        for x in range(math.ceil(len(rows[0]) / TILE_SIZE)):
            parts = [row[x * TILE_SIZE:(x + 1) * TILE_SIZE] for row in rows]
            emit(level, x, tile_rows[level], _png(len(parts[0]), len(parts), 3,
                                                  b"".join(b"\0" + part for part in parts), palette))
        tile_rows[level] += 1

    for number, row in enumerate(_decode_rows(chart, data)):
        for level in range(chart.levels):
            if number % (1 << level):
                break
            bands[level].append(row[::1 << level])
            if len(bands[level]) == TILE_SIZE:
                flush(level)
    for level in range(chart.levels):
        if bands[level]:
            flush(level)


_open_tiles: OrderedDict[Path, ChartTiles] = OrderedDict()
_open_lock = threading.Lock()


def _tile_file(source: Path, cache_dir: Path) -> Path:
    return cache_dir / f"{_source_key(source)}.{'tiles' if np is not None else 'thin-tiles'}"


def ready_tiles(path: str | Path, cache_dir: str | Path, remember: bool = True) -> ChartTiles | None:
    """Tiles made earlier for this chart, or None if there are none that can be read."""
    destination = _tile_file(Path(path).resolve(), Path(cache_dir))
    with _open_lock:
        tiles = _open_tiles.get(destination)
        if not destination.is_file():
            _open_tiles.pop(destination, None)
            return None
        if tiles is None:
            try:
                tiles = ChartTiles(destination)
            except (OSError, ValueError, struct.error):
                return None  # Damaged; it is made again.
        if remember:
            _open_tiles[destination] = tiles
            _open_tiles.move_to_end(destination)
            while len(_open_tiles) > 64:
                _open_tiles.popitem(last=False)
        return tiles


def build_tiles(path: str | Path, cache_dir: str | Path) -> None:
    """Cut a chart into tiles at full size and at each halving.

    They are kept in one file in the app's own cache. The chart is only read.
    Callers must not run this for the same chart at the same time.
    """
    source, cache_dir = Path(path).resolve(), Path(cache_dir)
    destination = _tile_file(source, cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    chart, index = inspect_kap(source), {}
    temporary = destination.with_suffix(".tmp")
    try:
        with temporary.open("wb") as handle:
            handle.write(_TILE_MAGIC)

            def emit(level: int, x: int, y: int, payload: bytes) -> None:
                index[f"{level}/{x}/{y}"] = (handle.tell(), len(payload))
                handle.write(payload)

            (_averaged_levels if np is not None else _thinned_levels)(chart, source.read_bytes(), emit)
            start = handle.tell()
            handle.write(json.dumps(index).encode() + struct.pack(">Q", start))
        _replace(temporary, destination)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise
    # Whole-chart image made by versions up to 0.7.7.
    destination.with_suffix(".png").unlink(missing_ok=True)


def open_tiles(path: str | Path, cache_dir: str | Path) -> ChartTiles:
    """Tiles of a chart, made now if necessary."""
    tiles = ready_tiles(path, cache_dir)
    if tiles is None:
        build_tiles(path, cache_dir)
        tiles = ready_tiles(path, cache_dir)
    if tiles is None:
        raise KapError("Chart tiles could not be read back")
    return tiles


def cached_png(path: str | Path, cache_dir: str | Path) -> tuple[KapChart, Path]:
    """Return a deterministic local-state PNG cache for an external KAP chart."""
    source = Path(path).resolve()
    cache_dir = Path(cache_dir)
    cache_dir.mkdir(parents=True, exist_ok=True)
    destination = cache_dir / f"{_source_key(source)}.png"
    chart = inspect_kap(source)
    if not destination.exists():
        _, payload = decode_kap_png(source)
        temporary = destination.with_suffix(".tmp")
        temporary.write_bytes(payload)
        _replace(temporary, destination)
    return chart, destination
