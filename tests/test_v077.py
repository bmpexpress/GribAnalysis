"""v0.7.7: decoder corrections, decoded cache, map windows, imports and boat data."""
import base64
import math
import shutil
import struct
import subprocess
from support import TemporaryDirectory
import time
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import nightjar_weather
from nightjar_weather import grib2, grib_cache, server, ukv
from nightjar_weather.grib2 import GribError, Grid, inspect_file
from nightjar_weather.live_expedition import FastPacketAssembler, LiveExpedition, decode_expedition_line, decode_n2k_line
from nightjar_weather.server import Application

ROOT = Path(__file__).resolve().parents[1]
UTC = timezone.utc
NI, NJ = 12, 9
REFERENCE_X, REFERENCE_Y = 70688.7947, -466802.3348  # From PROJ.
WEB = ROOT / "src/nightjar_weather/web"


def _bits(values, width):
    text = "".join(f"{value:0{width}b}" for value in values) if width else ""
    text += "0" * (-len(text) % 8)
    return bytes(int(text[i:i + 8], 2) for i in range(0, len(text), 8))


def _signed(value, size):
    return (abs(value) | (1 << (size * 8 - 1)) if value < 0 else value).to_bytes(size, "big")


def _section(number, body):
    return struct.pack(">IB", len(body) + 5, number) + body


def complex_sections(codes, missing_mode, order=2, group=7):
    """Independent encoder for template 5.3, or 5.2 with order 0; None is a missing point."""
    present = [code for code in codes if code is not None]
    if order == 0:
        steps = present
    elif order == 1:
        steps = [0] + [b - a for a, b in zip(present, present[1:])]
    else:
        steps = [0, 0] + [c - 2 * b + a for a, b, c in zip(present, present[1:], present[2:])]
    low = min(steps[order:]) if order else 0
    steps = iter([0] * order + [step - low for step in steps[order:]])
    residuals = [None if code is None else next(steps) for code in codes]
    refs, widths, lengths, body = [], [], [], ""
    ref_bits = 14
    for start in range(0, len(residuals), group):
        part = residuals[start:start + group]
        real = [value for value in part if value is not None]
        lengths.append(len(part))
        if not real:
            refs.append((1 << ref_bits) - 1); widths.append(0); continue
        ref, spread = min(real), max(real) - min(real)
        width = 0 if not spread and len(real) == len(part) else (spread + missing_mode).bit_length() + 1
        refs.append(ref); widths.append(width)
        for value in part:
            if width:
                body += f"{(1 << width) - 1 if value is None else value - ref:0{width}b}"
    body += "0" * (-len(body) % 8)
    packed = bytes(int(body[i:i + 8], 2) for i in range(0, len(body), 8))
    template = (struct.pack(">f", 10.0) + _signed(-1, 2) + _signed(1, 2) + bytes([ref_bits, 0, 1, missing_mode])
                + bytes(8) + struct.pack(">I", len(refs)) + bytes([0, 5]) + struct.pack(">I", 0)
                + bytes([1]) + struct.pack(">I", lengths[-1]) + bytes([4, order, 3][:3 if order else 1]))
    descriptors = b"".join(_signed(value, 3) for value in [*present[:order], low]) if order else b""
    data = descriptors + _bits(refs, ref_bits) + _bits(widths, 5) + _bits(lengths, 4) + packed
    return _section(5, struct.pack(">IH", len(codes), 3 if order else 2) + template), _section(7, data)


def simple_sections(codes, bits=11):
    template = struct.pack(">f", 10.0) + _signed(-1, 2) + _signed(1, 2) + bytes([bits, 0])
    return (_section(5, struct.pack(">IH", len(codes), 0) + template), _section(7, _bits(codes, bits)))


def message(reference, fields):
    """One GRIB2 message; fields are (category, parameter, hour, section5, section7)."""
    grid = bytes(1) + struct.pack(">IBBH", NI * NJ, 0, 0, 0) + bytes(16) + struct.pack(">II", NI, NJ) + bytes(8)
    grid += _signed(52000000, 4) + _signed(-4000000, 4) + bytes([0x30]) + _signed(50000000, 4)
    grid += _signed(-1250000, 4) + struct.pack(">II", 250000, 250000) + bytes([0])
    body = _section(1, struct.pack(">HHBBBHBBBBBBB", 85, 0, 1, 1, 1, reference.year, reference.month,
                                   reference.day, reference.hour, 0, 0, 0, 1)) + _section(3, grid)
    for category, parameter, hour, section5, section7 in fields:
        product = bytes(4) + bytes([category, parameter]) + bytes(6) + bytes([1]) + struct.pack(">I", hour)
        product += bytes([103, 0]) + struct.pack(">I", 10) + bytes([255, 0]) + bytes(4)
        body += _section(4, product) + section5 + _section(6, bytes([255])) + section7
    total = 16 + len(body) + 4
    return b"GRIB" + bytes([0, 0, 0, 2]) + struct.pack(">Q", total) + body + b"7777"


CODES = [int(900 + 300 * math.sin(i / 5) + 7 * (i % 3)) for i in range(NI * NJ)]
WITH_GAPS = [None if 20 <= i < 38 or i in (3, 60, 107) else code for i, code in enumerate(CODES)]


def expected(code):
    return math.nan if code is None else (10 + code * 0.5) * 0.1


def write_wind(path, reference=None, hours=3, codes=WITH_GAPS):
    reference = reference or datetime.now(UTC).replace(minute=0, second=0, microsecond=0)
    fields = [(2, parameter, hour, *complex_sections(codes, 1))
              for hour in range(hours) for parameter in (2, 3)]
    path.write_bytes(message(reference, fields))
    return reference


class Base(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.tmp = Path(temporary.name)

    def app(self, name="state"):
        app = Application(self.tmp / name)
        self.addCleanup(app.live_expedition.stop)
        return app

    def assertValues(self, actual, codes):
        self.assertEqual(len(actual), len(codes))
        for value, code in zip(actual, codes):
            if code is None:
                self.assertTrue(math.isnan(value))
            else:
                self.assertAlmostEqual(float(value), expected(code), places=4)


class DecoderTests(Base):
    def decoders(self):
        yield "python", mock.patch.object(grib2, "np", None)
        if grib2.np is not None:
            yield "numpy", mock.patch.object(grib2, "np", grib2.np)

    def decode(self, sections, codes):
        path = self.tmp / "field.grb2"
        path.write_bytes(message(datetime(2026, 12, 20, tzinfo=UTC), [(2, 2, 0, *sections)]))
        for name, patch in self.decoders():
            with self.subTest(name), patch:
                self.assertValues(inspect_file(path).fields[0].values.load(), codes)

    def test_spatial_differencing_first_values_are_not_applied_twice(self):
        for order in (1, 2):
            self.decode(complex_sections(CODES, 0, order), CODES)

    def test_missing_points_do_not_disturb_the_points_after_them(self):
        for order in (1, 2):
            for mode in (1, 2):
                self.decode(complex_sections(WITH_GAPS, mode, order), WITH_GAPS)

    def test_whole_group_can_be_missing(self):
        codes = [None] * 14 + CODES[14:]
        self.decode(complex_sections(codes, 1), codes)

    def test_simple_packing(self):
        self.decode(simple_sections(CODES), CODES)

    def test_scan_reads_metadata_without_decoding(self):
        path = self.tmp / "wind.grb2"
        write_wind(path)
        with mock.patch.object(grib2, "_decode_field", side_effect=AssertionError("decoded")):
            item = inspect_file(path)
            self.assertEqual(sorted(item.layer_catalog()), ["wind"])
        self.assertEqual(len(item.fields), 6)

    def test_changed_source_is_not_decoded_with_old_offsets(self):
        path = self.tmp / "wind.grb2"
        write_wind(path)
        item = inspect_file(path)
        path.write_bytes(path.read_bytes() + b"x")
        self.assertIsNone(item.fields[0].data())
        self.assertIsNotNone(item.fields[0].values)  # Not marked as faulty.

    def test_nearest_index_matches_exhaustive_search(self):
        for scan in (0x00, 0x40, 0x80, 0x10, 0x20, 0x70, 0xF0):
            west, north = -4.0, 52.0
            lon1 = west + (NI - 1) * .25 if scan & 0x80 else west
            lat1 = north - (NJ - 1) * .25 if scan & 0x40 else north
            grid = Grid(0, NI * NJ, NI, NJ, lat1, lon1, None, None, .25, .25, scan)
            points = list(grid.coordinates())
            for lat, lon in ((51.11, -3.07), (50.4, -1.3), (55, -9), (49, 3), (52, -4)):
                best = min(range(len(points)), key=lambda i: (points[i][0] - lat) ** 2 +
                           ((points[i][1] - lon) * math.cos(math.radians(lat))) ** 2)
                self.assertEqual(grid.nearest_index(lat, lon), best, (scan, lat, lon))


class CacheTests(Base):
    def test_cache_round_trip_is_lossless_and_independent_of_the_source(self):
        path, cache = self.tmp / "wind.grb2", self.tmp / "c.njwx"
        write_wind(path)
        item = inspect_file(path)
        before = [list(field.values.load()) for field in item.fields]
        grib_cache.write(item, cache, [(51.0, -2.5)])
        path.unlink()
        loaded = grib_cache.read(cache, path)
        for values, field in zip(before, loaded.fields):
            self.assertEqual(repr([float(v) for v in values]), repr([float(v) for v in field.values.load()]))
            self.assertIn(field.grid.nearest_index(51.0, -2.5), field.samples)
        with mock.patch.object(grib_cache, "np", None):
            self.assertEqual(repr([float(v) for v in before[0]]),
                             repr([float(v) for v in loaded.fields[0].values._loader()]))

    def test_damaged_cache_is_rejected(self):
        bad = self.tmp / "bad.njwx"
        bad.write_bytes(grib_cache.MAGIC + struct.pack("<Q", 16) + b"nonsense")
        with self.assertRaises(GribError):
            grib_cache.read(bad, bad)


class MapWindowTests(Base):
    def item(self):
        path = self.tmp / "wind.grb2"
        self.when = write_wind(path, codes=CODES)
        return inspect_file(path)

    def test_nodes_and_colour_range_do_not_depend_on_the_view(self):
        item = self.item()
        first = item.map_window(self.when, "wind", (-3.6, 50.6, -2.1, 51.6))
        second = item.map_window(self.when, "wind", (-3.1, 50.4, -1.6, 51.4))
        self.assertEqual((first["minimum"], first["maximum"]), (second["minimum"], second["maximum"]))

        def nodes(layer):
            g = layer["grid"]
            return {(round(g["north"] - r * g["dlat"], 6), round(g["west"] + c * g["dlon"], 6)): g["u"][r * g["cols"] + c]
                    for r in range(g["rows"]) for c in range(g["cols"])}
        a, b = nodes(first), nodes(second)
        self.assertTrue(set(a) & set(b))
        self.assertTrue(all(a[key] == b[key] for key in set(a) & set(b)))
        self.assertAlmostEqual(a[(51.0, -3.0)], item.fields[0].value_at(51.0, -3.0), places=3)

    def test_large_views_are_thinned_and_fallback_agrees(self):
        item = self.item()
        thin = item.map_window(self.when, "wind", (-10, 40, 10, 60), max_cols=4, max_rows=4)
        self.assertEqual(thin["step"], 4)
        with mock.patch.object(grib2, "np", None):
            slow = item.map_window(self.when, "wind", (-10, 40, 10, 60), max_cols=4, max_rows=4)
        self.assertEqual(thin, slow)

    def test_missing_layer_is_reported(self):
        self.assertFalse(self.item().map_window(self.when, "gust", (-4, 50, -1, 52))["available"])


class ImportTests(Base):
    def folder(self):
        folder = self.tmp / "gribs"
        folder.mkdir()
        write_wind(folder / "wind.grb2")
        (folder / "protected.gre").write_bytes(b"grbenc01" + bytes(40))
        (folder / "protected.gre.txt").write_bytes(b"grbenc01" + bytes(40))
        return folder

    @staticmethod
    def wait(condition):
        for _ in range(200):
            if condition():
                return
            time.sleep(0.05)
        raise AssertionError("Timed out")

    def finish(self, app):
        app.stop_event.set()
        for _ in range(100):
            with app._cache_lock:
                pass
            if not any("nightjar-decode" == thread.name for thread in server.threading.enumerate()):
                return
            time.sleep(0.05)

    def test_protected_files_are_ignored_and_no_raw_copy_is_kept(self):
        folder, app = self.folder(), self.app()
        results = app.scan_folder(str(folder))
        self.assertEqual([item["name"] for item in results], ["wind.grb2"])
        self.assertEqual(app.errors, [])
        raw = (folder / "wind.grb2").read_bytes()
        for path in app.state_dir.rglob("*"):
            self.assertFalse(path.is_file() and path.read_bytes() == raw, path)

    def test_background_decode_restore_and_failed_replacement(self):
        folder, app = self.folder(), self.app()
        source = folder / "wind.grb2"
        app.start_background_loading()
        app.scan_folder(str(folder))
        key = str(source.resolve())
        self.wait(lambda: grib_cache.is_cached(app.files[key]))
        self.finish(app)

        again = self.app()
        with mock.patch("nightjar_weather.server.inspect_file", side_effect=AssertionError("decoded")), \
                mock.patch.object(Path, "iterdir", autospec=True, side_effect=self.no_listing(folder)):
            again._startup_load()
        self.assertEqual(list(again.files), [key])

        source.write_bytes(b"GRIB" + b"broken" * 10)
        result = again.scan_folder(str(folder))[0]
        self.assertEqual(result["scan_status"], "replacement_failed")
        self.assertTrue(result["previous_usable_retained"])
        self.assertIsNotNone(again.files[key].wind_at(51, -3, datetime.now(UTC)))

    @staticmethod
    def no_listing(folder):
        original = Path.iterdir

        def listing(path):
            if path == folder:
                raise AssertionError("The external folder was listed at startup")
            return original(path)
        return listing

    def test_changed_source_is_not_restored_at_startup(self):
        folder, app = self.folder(), self.app()
        source = folder / "wind.grb2"
        app.scan_folder(str(folder))
        key = str(source.resolve())
        app._store_decoded(app.files[key], app.file_meta[key]["fingerprint"], "wind.grb2", "t")
        source.write_bytes(source.read_bytes() + b"extra")
        again = self.app()
        again._startup_load()
        self.assertEqual(again.files, {})

    def test_old_caches_and_legacy_copies_are_removed_but_nothing_else(self):
        app = self.app()
        legacy = [app.grib_cache_dir / f"v3-{'a' * 64}.pickle", app.grib_backup_dir / f"{'b' * 12}-{'c' * 12}-x.grb"]
        app.grib_backup_dir.mkdir()
        kept = [app.grib_backup_dir / "notes.txt", app.import_dir / "mine.grb2", app.grib_cache_dir / "other.txt"]
        for path in legacy + kept:
            path.write_bytes(b"x")
        old = (datetime.now(UTC) - timedelta(hours=80)).isoformat()
        recent = datetime.now(UTC).isoformat()
        for fingerprint, valid in (("1" * 64, old), ("2" * 64, recent), ("3" * 64, None)):
            app._cached_grib_path(fingerprint).write_bytes(b"x")
            if valid:
                app.file_meta[fingerprint] = {"fingerprint": fingerprint, "valid_to": valid, "imported_at": old}
        app._remove_legacy_copies()
        app._prune_grib_cache()
        self.assertFalse(any(path.exists() for path in legacy))
        self.assertTrue(all(path.exists() for path in kept))
        self.assertEqual([app._cached_grib_path(d * 64).exists() for d in "123"], [False, True, False])

    def test_default_folder_is_used_only_when_none_is_saved(self):
        default = self.tmp / "expedition"
        default.mkdir()
        with mock.patch.object(server, "DEFAULT_GRIB_FOLDER", default):
            self.assertEqual(self.app("a").store.get_setting("grib_folder"), str(default))
            app = self.app("b")
            app.store.set_setting("grib_folder", str(self.tmp))
            self.assertEqual(self.app("b").store.get_setting("grib_folder"), str(self.tmp))


@unittest.skipIf(grib2.np is None, "NumPy is not installed")
class UkvTests(unittest.TestCase):
    def test_projection_matches_reference_values(self):
        # Reference values from PROJ: +proj=laea +lat_0=54.9 +lon_0=-2.5 (GRS80 axes).
        x, y = ukv.laea(grib2.np.array([54.9, 50.7]), grib2.np.array([-2.5, -1.5]), 54.9, -2.5,
                        6378137.0, 6356752.31414036)
        self.assertAlmostEqual(float(x[0]), 0, places=3)
        self.assertAlmostEqual(float(y[0]), 0, places=3)
        self.assertAlmostEqual(float(x[1]), REFERENCE_X, places=2)
        self.assertAlmostEqual(float(y[1]), REFERENCE_Y, places=2)

    def test_newest_run_reaching_the_horizon_is_chosen(self):
        now = datetime(2026, 12, 23, 10, 30, tzinfo=UTC)
        published = {"20261223T0700Z": 12, "20261223T0600Z": 54}

        def exists(key):
            run, lead = key.split("/")[1], int(key.split("-PT")[1][:4])
            return published.get(run, -1) >= lead
        self.assertEqual(ukv.latest_run(12, now, exists).hour, 7)
        self.assertEqual(ukv.latest_run(54, now, exists).hour, 6)
        with self.assertRaises(GribError):
            ukv.latest_run(54, now, lambda key: False)

    def test_packed_values_keep_missing_points(self):
        packed = ukv.PackedValues(grib2.np.array([-3.21, math.nan, 12.5]), 0.01)
        values = packed()
        self.assertAlmostEqual(float(values[0]), -3.21, places=5)
        self.assertTrue(math.isnan(values[1]))


class BoatTests(unittest.TestCase):
    WAYPOINT = (struct.pack("<BIBIHHHIIiih", 1, 185200, 0, 36000 * 10000, 20810, 15708, 7854, 7, 8,
                            506500000, -13000000, 500))

    @staticmethod
    def yacht(pgn, payload):
        return f"!PDGY,{pgn},255,{base64.b64encode(payload).decode()}"

    @staticmethod
    def frames(pgn, payload):
        can_id = f"{(3 << 26) | (pgn << 8) | 35:08X}"
        parts, rest, index = [bytes([0x40, len(payload)]) + payload[:6]], payload[6:], 1
        while rest:
            parts.append((bytes([0x40 | index]) + rest[:7]).ljust(8, b"\xff"))
            rest, index = rest[7:], index + 1
        return [f"can0 {can_id}#{part.hex()}" for part in parts]

    def test_waypoint_never_becomes_the_boat_position(self):
        self.assertEqual(len(self.WAYPOINT), 34)
        _pgn, values = decode_n2k_line(self.yacht(129284, self.WAYPOINT), "n2k_digital_yacht")
        self.assertAlmostEqual(values["wp_distance_nm"], 1.0)
        self.assertAlmostEqual(values["wp_bearing"], 45, places=2)
        self.assertAlmostEqual(values["wp_lat"], 50.65)
        self.assertAlmostEqual(values["wp_lon"], -1.3)
        self.assertEqual(values["wp_bearing_reference"], "true")
        self.assertTrue(all(key.startswith("wp_") for key in values))
        live = LiveExpedition(mock.Mock())
        live.config["input_format"] = "n2k_digital_yacht"
        live._record_line(self.yacht(129284, self.WAYPOINT))
        self.assertNotIn("lat", live.values)
        self.assertIsNone(live._pgn_position_at)

    def test_time_to_mark(self):
        payload = struct.pack("<BiBI", 1, 90500, 0xF2, 8)
        _pgn, values = decode_n2k_line(self.yacht(129301, payload), "n2k_digital_yacht")
        self.assertEqual((values["wp_time_to_mark_s"], values["wp_mark_type"], values["wp_mark_id"]), (90.5, 2, 8))

    def test_can_frames_are_joined_and_a_lost_frame_discards_the_message(self):
        frames, assembler = self.frames(129284, self.WAYPOINT), FastPacketAssembler()
        results = [decode_n2k_line(frame, "n2k_standard", assembler) for frame in frames]
        self.assertEqual([item for item in results if item][0],
                         decode_n2k_line(self.yacht(129284, self.WAYPOINT), "n2k_digital_yacht"))
        del frames[2]
        self.assertFalse(any(decode_n2k_line(frame, "n2k_standard", FastPacketAssembler()) for frame in frames))

    def test_single_can_fragment_of_a_position_message_is_not_a_position(self):
        frame = self.frames(129029, bytes(43))[0]
        self.assertIsNone(decode_n2k_line(frame, "n2k_standard"))

    def test_derived_ground_wind_is_shown_but_not_stored(self):
        store = mock.Mock()
        live = LiveExpedition(store)
        live.config["input_format"] = "n2k_digital_yacht"
        north = round(math.radians(0) * 10000)
        for pgn, payload in (
                (129025, struct.pack("<ii", 506000000, -13000000)),
                (127250, struct.pack("<BHHHB", 1, north, 0x7FFF, 0x7FFF, 0xFC)),
                (129291, struct.pack("<BBHHH", 1, 0xFC, 0, 200, 0xFFFF)),
                (130306, struct.pack("<BHHBBB", 1, 1000, 0, 0xFC, 255, 255))):
            live._record_line(self.yacht(pgn, payload))
        ground = live.public_status()["ground_wind"]
        # 10 m/s from the north over water that itself moves north at 2 m/s.
        self.assertFalse(ground["scored"])
        self.assertEqual(ground["method"], "true_wind_plus_current")
        self.assertAlmostEqual(ground["speed_kn"], 8 * 1.9438444924, places=2)
        store.add_observations.assert_not_called()


class ExpeditionFormatTests(unittest.TestCase):
    # Messages posted by a user on Expedition's forum, with their checksums.
    BOAT = "#0,50,38.6,15,23.2,51,11.371,17,-0.2,1,11.728,13,42.7,2,118.5,3,10.42,18,-4.2*3C"
    GPS = "#0,48,-27.83562,49,153.605404,41,1.4,39,1,43,12,44,0,45,13.81,46,0.01,47,3,146,45464.92426*0D"

    @staticmethod
    def message(body):
        checksum = 0
        for byte in body.encode():
            checksum ^= byte
        return f"{body}*{checksum:02X}"

    def test_published_messages_decode(self):
        self.assertEqual(decode_expedition_line(self.GPS, "expedition_true"), {"lat": -27.83562, "lon": 153.605404})
        self.assertEqual(decode_expedition_line(self.BOAT + "\r\n", "expedition_true"),
                         {"cog": 38.6, "sog": 11.371, "depth_m": -0.2, "hdg": 42.7, "awa": 118.5, "aws": 10.42})

    def test_damaged_messages_commands_and_other_boats_are_ignored(self):
        for line in (self.BOAT.replace("38.6", "38.7"), self.BOAT[:-3], "#L,P*13", self.message("#1,5,12"), ""):
            self.assertIsNone(decode_expedition_line(line, "expedition_true"), line)

    def run_live(self, input_format, *bodies):
        store = mock.Mock()
        live = LiveExpedition(store)
        live.config["input_format"] = input_format
        for body in bodies:
            live._record_line(self.message(body))
        return live, [call.args[0][0] for call in store.add_observations.call_args_list]

    def test_wind_is_stored_only_with_a_position_and_true_directions(self):
        wind, position = "#0,95,12.5,94,250", "#0,48,50.6,49,-1.3"
        self.assertEqual(self.run_live("expedition_true", wind)[1], [])
        _live, stored = self.run_live("expedition_true", position, wind, "#0,95,13")
        self.assertEqual([(item.wind_speed_kn, item.wind_direction_deg) for item in stored], [(12.5, 250), (13, 250)])
        live, stored = self.run_live("expedition_magnetic", position, wind)
        self.assertEqual(stored, [])
        self.assertNotIn("gwd", live.values)
        self.assertEqual(live.values["gws"], 12.5)


class InterfaceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.page = (WEB / "index.html").read_text(encoding="utf-8")
        cls.script = (WEB / "app.js").read_text(encoding="utf-8")

    def test_release_records_agree(self):
        version = nightjar_weather.__version__
        self.assertIn(f'version = "{version}"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"))
        for name in ("README.md", "AI_CONTEXT.md", "CHANGELOG.md", "RELEASE_NOTES.md", "Known_Issues.md"):
            head = "\n".join((ROOT / name).read_text(encoding="utf-8").splitlines()[:12])
            self.assertIn(version, head, name)

    def test_every_tool_is_on_the_ribbon(self):
        self.assertNotIn("window-picker", self.page)
        ribbon = self.page.split("<main")[0]
        for label in ("Forecasts", "Forecast layers", "Live Weather", "Stations", "Fixed Point Forecast", "Analysis",
                      "Scoring matrix", "Live Boat Data", "Log Replay", "Basemap", "Settings / Diagnostics", "Stop app"):
            self.assertIn(f'aria-label="{label}"', ribbon)
        self.assertNotIn("Expedition sources", self.page)
        for identifier in ("busyIndicator", "nowTime", "downloadUkv"):
            self.assertIn(f'id="{identifier}"', self.page)
        self.assertNotIn("`Local v", self.script)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_map_and_axis_helpers(self):
        script = r"""
const assert=require('assert'),F=require(process.argv[1]);
const u=[0,0,-5,-5],v=[-5,-5,0,0];
const layer={minimum:0,maximum:10,grid:{north:51,west:-2,dlat:1,dlon:1,rows:2,cols:2,u,v}};
let s=F.sample(layer,-1.5,51);assert.equal(Math.round(s.direction),0);
s=F.sample(layer,-1.5,50.5);assert.equal(Math.round(s.direction),45);assert(Math.abs(s.u+2.5)<1e-9);
assert.equal(F.sample(layer,3,51),null);
layer.grid.u=[null,0,-5,-5];assert.equal(F.sample(layer,-2,51),null);assert(F.sample(layer,-1,51));
assert.equal(F.pixels(layer,false)[3],0);assert.equal(F.pixels(layer,false)[7],122);
const flat={minimum:0,maximum:7,grid:{north:1,west:0,dlat:1,dlon:1,rows:2,cols:2,values:[0,7,0,7]}};
const lines=F.contours(flat);assert.equal(lines.length,6);assert(lines.every(l=>l.lines.length===1&&Math.abs(l.lines[0][0]-l.level/7)<1e-9));
const a=F.lattice(flat,[0,0,1,1],.5,.5),b=F.lattice(flat,[.4,0,1,1],.5,.5);
assert.equal(a.length,9);assert(b.every(p=>a.some(q=>q.lon===p.lon&&q.lat===p.lat)));
assert.deepEqual([.03,.05,.7,3].map(F.latticeStep).map(x=>+x.toFixed(4)),[.05,.05,1,5]);
assert.deepEqual([12,12.04,6.25,0,-0.01].map(F.axisLabel),['12','12','6.3','0','0']);
assert.equal(F.nearestTimeIndex(['2026-12-23T00:00Z','2026-12-23T03:00Z','2026-12-23T06:00Z'],+new Date('2026-12-23T04:00Z')),1);
"""
        result = subprocess.run(["node", "-e", script, str(WEB / "field_render.js")], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    @unittest.skipUnless(shutil.which("node"), "Node is not installed")
    def test_wind_arrow_points_downwind(self):
        line = next(line for line in self.script.splitlines() if line.startswith("function drawWindGlyph("))
        script = "const MAP_DATA_COLOR='';" + line + """
const moves=[],c={save(){},restore(){},beginPath(){},stroke(){},closePath(){},fill(){},moveTo(x,y){moves.push([x,y])},lineTo(x,y){moves.push([x,y])}};
drawWindGlyph(c,0,0,10,0);if(!(moves[1][1]>0&&Math.abs(moves[1][0])<1e-9))throw new Error('north wind must point south '+moves[1]);"""
        result = subprocess.run(["node", "-e", script], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)


if __name__ == "__main__":
    unittest.main()
