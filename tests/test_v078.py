"""v0.7.8: ground wind, chart tiles, fixed point panels, removal and overall agreement."""
import shutil
import struct
import subprocess
import threading
import time
import unittest
import urllib.error
import urllib.request
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from nightjar_weather import kap
from nightjar_weather.live_expedition import LiveExpedition
from nightjar_weather.providers import STATION_CATALOG
from nightjar_weather.server import Application, Handler, Server
from nightjar_weather.storage import Observation
from test_stage3 import FakeForecast
import test_v077  # As a module, so that its tests are not collected twice.
from test_v077 import WEB, write_wind

UTC = timezone.utc
NOW = datetime(2026, 12, 23, 12, tzinfo=UTC)


class GroundWindTests(unittest.TestCase):
    POSITION = "#0,48,50.7712,49,-1.3284"
    # Values from a capture of Expedition's own output.
    WATER = "#0,5,11.72,6,197.9,11,45.7,12,2.064"

    def live(self, *bodies, input_format="expedition_true"):
        return test_v077.ExpeditionFormatTests.run_live(test_v077.ExpeditionFormatTests(), input_format, *bodies)

    def test_expedition_ground_wind_is_stored_and_water_wind_is_not(self):
        live, stored = self.live(self.POSITION, "#0,5,11.72,6,197.9", "#0,94,201.94,95,13.564,5,11.72")
        self.assertEqual([(item.wind_speed_kn, item.wind_direction_deg) for item in stored], [(13.564, 201.94)])
        ground = live.public_status()["ground_wind"]
        self.assertEqual((ground["method"], ground["scored"]), ("expedition_gwd_gws", True))

    def test_water_wind_plus_current_matches_expedition(self):
        # Apparent wind is also present, and is not preferred.
        live, stored = self.live(self.POSITION, "#0,2,67.4,3,14.05,13,99.7,50,91.8,51,7.698", self.WATER)
        self.assertEqual(len(stored), 1)
        self.assertAlmostEqual(stored[0].wind_speed_kn, 13.564, delta=.03)
        self.assertAlmostEqual(stored[0].wind_direction_deg, 201.94, delta=.1)
        self.assertEqual(live.public_status()["ground_wind"]["method"], "true_wind_plus_current")

    def test_calculated_gust_is_the_highest_ground_wind_of_ten_minutes(self):
        live = LiveExpedition(mock.Mock())
        for minute, speed in ((0, 20), (3, 12), (6, 15), (9, 11)):
            live._note_ground_wind(speed, 200 + minute, minute * 60)
        with mock.patch("nightjar_weather.live_expedition.time.monotonic", return_value=9 * 60):
            self.assertEqual(live._calculated_gust(), {"speed_kn": 20, "direction_deg": 200, "minutes": 9})
        with mock.patch("nightjar_weather.live_expedition.time.monotonic", return_value=11 * 60):
            self.assertEqual(live._calculated_gust(), {"speed_kn": 15, "direction_deg": 206, "minutes": 10})
        with mock.patch("nightjar_weather.live_expedition.time.monotonic", return_value=60 * 60):
            self.assertIsNone(live._calculated_gust())

    def test_boat_points_along_heading_then_course(self):
        live, _stored = self.live(self.POSITION, "#0,50,91.8")
        self.assertEqual(live.public_status()["boat"]["reference"], "cog")
        live, _stored = self.live(self.POSITION, "#0,50,91.8,13,99.7")
        boat = live.public_status()["boat"]
        self.assertEqual((boat["reference"], boat["direction_deg"]), ("hdg", 99.7))

    def test_stopping_keeps_the_settings_and_the_old_worker_stays_stopped(self):
        live = LiveExpedition(mock.Mock())
        config = {"enabled": True, "mode": "udp_listener", "host": "127.0.0.1", "port": 45871,
                  "input_format": "expedition_true"}
        live.configure(config)
        first = live.thread, live.stop_event
        status = live.configure({**config, "enabled": False})
        self.assertFalse(status["connected"] or status["configured"])
        self.assertEqual((status["config"]["mode"], status["config"]["port"]), ("udp_listener", 45871))
        live.configure(config)
        self.assertTrue(first[1].is_set())
        self.assertIsNot(first[1], live.stop_event)
        live.stop()
        first[0].join(3)
        self.assertFalse(first[0].is_alive())


class AppTests(test_v077.Base):
    def app(self):
        return Application(self.tmp / "state")

    def test_old_boat_readings_in_water_wind_are_left_out(self):
        app = self.app()
        forecast = FakeForecast(self.tmp / "a.grb", [NOW], speed=11.0)
        app.files[str(forecast.path)] = forecast
        app.store.add_observations([
            Observation("Expedition", "EXPEDITION_BOAT", "Boat", (NOW - timedelta(minutes=index)).isoformat(),
                        50.0, -3.0, wind_speed_kn=10.0, wind_direction_deg=250.0, quality=quality)
            for index, quality in enumerate(("expedition-network-true-north", "expedition-live",
                                             "expedition-live-expedition_gwd_gws"))])
        result = app.comparison("EXPEDITION_BOAT", 3, now=NOW)
        self.assertEqual(len(result["observations"]), 1)
        self.assertEqual(result["evidence"]["observation_exclusions"]["water_relative_wind"], 2)

    def test_overall_agreement_is_the_mean_over_common_stations(self):
        app = self.app()
        first, second = (FakeForecast(self.tmp / name, [NOW], speed=speed)
                         for name, speed in (("a.grb", 11.0), ("b.grb", 13.0)))
        first.model, second.model = "First", "Second"
        app.files.update({str(item.path): item for item in (first, second)})
        stations = STATION_CATALOG[:3]
        speeds = (10.0, 12.0, 11.0)
        app.store.add_observations([Observation(station.provider, station.station_id, station.station_name,
                                                NOW.isoformat(), 50.0, -3.0, wind_speed_kn=speed)
                                    for station, speed in zip(stations, speeds)])
        whole = second.wind_at
        third = stations[2].station_id
        limited = {}

        def comparison(station_id, *args, **kwargs):
            limited["on"] = station_id == third
            return Application.comparison(app, station_id, *args, **kwargs)

        second.wind_at = lambda *args: None if limited["on"] else whole(*args)
        app.comparison = comparison
        result = app.overall_agreement(3, now=NOW, mae_limit_kn=5)
        self.assertEqual(result["common_stations"], sorted(station.station_name for station in stations[:2]))
        scores = {item["model"]: (item["agreement"], item["station_count"]) for item in result["models"]}
        # First is 1 kn out at both; Second is 3 kn and 1 kn out.
        self.assertEqual(scores, {"First": (80.0, 3), "Second": (60.0, 2)})
        self.assertEqual(result["models"][0]["model"], "First")

    def test_removed_forecast_leaves_the_original_file(self):
        source = self.tmp / "gribs"
        source.mkdir()
        write_wind(source / "wind.grb2")
        before = (source / "wind.grb2").read_bytes()
        app = self.app()
        summary = app.scan_folder(str(source))[0]
        key = next(iter(app.files))
        meta = app.file_meta[key]
        app._store_decoded(app.files[key], meta["fingerprint"], "wind.grb2", "test")
        cache = app._cached_grib_path(meta["fingerprint"])
        self.assertTrue(cache.is_file())
        app.store.set_setting("excluded_grib_paths", [key])
        app.remove_grib(summary["id"])
        for _ in range(100):
            if not cache.exists():
                break
            time.sleep(.05)
        self.assertFalse(cache.exists())
        self.assertEqual((source / "wind.grb2").read_bytes(), before)
        self.assertEqual((app.files, app.store.get_setting("grib_inventory"),
                          app.store.get_setting("excluded_grib_paths")), ({}, {}, []))
        with self.assertRaises(ValueError):
            app.remove_grib(summary["id"])
        self.assertTrue(app.scan_folder(str(source))[0]["included"])

    def test_stopped_station_updates_stay_stopped(self):
        app = self.app()
        app.store.set_setting("station_updates_enabled", False)
        app.refresh_observations = mock.Mock()
        app.stop_event = mock.Mock()
        app.stop_event.wait.side_effect = [False, True]
        app.stop_event.is_set.return_value = False
        app.collector()
        app.refresh_observations.assert_not_called()
        self.assertFalse(app.status()["station_updates_enabled"])


def run_bytes(colour, count):
    """One run in a chart with four bits for each pixel."""
    count -= 1
    parts = []
    while count > 7:
        parts.insert(0, count & 127)
        count >>= 7
    parts.insert(0, colour << 3 | count)
    return bytes([part | 128 for part in parts[:-1]] + parts[-1:])


def write_chart(path, width, height):
    lines = ["BSB/NA=Test,NU=1,RA=%d,%d" % (width, height), "KNP/SC=150000,PR=MERCATOR", "IFM/4",
             "RGB/1,0,0,0", "RGB/2,200,100,40", "REF/1,0,0,51,-2", f"REF/2,{width},{height},50,-1", ""]
    rows = b""
    for number in range(height):
        prefix = bytes([number >> 7 | 128, number & 127]) if number > 127 else bytes([number])
        # Black and coloured rows alternate, so the mean lies half way between.
        rows += prefix + run_bytes(1 + number % 2, width) + b"\0"
    path.write_bytes("\r\n".join(lines).encode() + b"\x1a\0\4" + rows)


def png_pixels(data):
    width, height, _depth, kind = struct.unpack(">IIBB", data[16:26])
    body, at = b"", 8
    while at < len(data):
        size = struct.unpack(">I", data[at:at + 4])[0]
        if data[at + 4:at + 8] == b"IDAT":
            body += data[at + 8:at + 8 + size]
        at += size + 12
    raw, line = zlib.decompress(body), 1 + width * (3 if kind == 2 else 1)
    return width, height, kind, [raw[row * line + 1:(row + 1) * line] for row in range(height)]


class ChartTileTests(test_v077.Base):
    def setUp(self):
        super().setUp()
        self.chart = self.tmp / "charts" / "test.kap"
        self.chart.parent.mkdir()
        write_chart(self.chart, 1101, 700)

    def test_tiles_cover_the_chart_at_every_size(self):
        for library in {kap.np, None}:
            with self.subTest(numpy=library is not None), mock.patch.object(kap, "np", library):
                tiles = kap.open_tiles(self.chart, self.tmp / "cache")
                self.assertEqual(set(tiles.index), {"0/0/0", "0/1/0", "0/2/0", "0/0/1", "0/1/1", "0/2/1",
                                                    "1/0/0", "1/1/0", "2/0/0"})
                self.assertEqual(png_pixels(tiles.read(0, 2, 1))[:3], (1101 - 1024, 700 - 512, 3))
                self.assertEqual([row[0] for row in png_pixels(tiles.read(0, 0, 0))[3][:3]], [1, 2, 1])
                self.assertEqual(png_pixels(tiles.read(1, 1, 0))[:2], (551 - 512, 350))
                self.assertEqual(png_pixels(tiles.read(2, 0, 0))[:2], (276, 175))
                if library is not None:
                    self.assertEqual(png_pixels(tiles.read(1, 0, 0))[3][0][:3], bytes([100, 50, 20]))
                with self.assertRaises(kap.KapError):
                    tiles.read(3, 0, 0)

    def test_tiles_are_reused_and_damage_is_repaired(self):
        cache = self.tmp / "cache"
        path = kap.open_tiles(self.chart, cache).path
        with mock.patch.object(kap, "_decode_rows", side_effect=AssertionError):
            kap._open_tiles.clear()
            kap.open_tiles(self.chart, cache)
        path.write_bytes(b"broken")
        kap._open_tiles.clear()
        self.assertIn("0/0/0", kap.open_tiles(self.chart, cache).index)
        self.assertEqual([item.name for item in cache.iterdir()], [path.name])

    def test_page_receives_tiles_only_for_known_charts(self):
        app = Application(self.tmp / "state")
        app.configure_basemap({"folder": str(self.chart.parent), "selected": "test.kap", "enabled": True})
        listed = app.basemap_tiles([-3, 49, 0, 52], 100)["tiles"][0]
        self.assertEqual((listed["format"], listed["width"], listed["height"]), ("KAP", 1101, 700))
        server = Server(("127.0.0.1", 0), Handler, app)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_port}/api/basemap-tile?level=0&x=0&y=0&name="
        try:
            with mock.patch.object(Handler, "log_message"):
                # The first request starts the work; the page asks again until it is done.
                for _ in range(300):
                    with urllib.request.urlopen(base + "test.kap") as response:
                        if response.status == 200:
                            break
                    time.sleep(.1)
                with urllib.request.urlopen(base + "test.kap") as response:
                    self.assertEqual(response.headers["Content-Type"], "image/png")
                    self.assertEqual(png_pixels(response.read())[:2], (512, 512))
                with self.assertRaises(urllib.error.HTTPError) as caught:
                    urllib.request.urlopen(base + "..%2Fstate%2Fnightjar.db")
                caught.exception.close()
        finally:
            app.charts.stop()
            server.shutdown()
            server.server_close()


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class ScriptTests(unittest.TestCase):
    def node(self, module, script):
        result = subprocess.run(["node", "-e", "const assert=require('assert'),M=require(process.argv[1]);" + script,
                                 str(WEB / module)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_tile_plan(self):
        self.node("basemap_tiles.js", r"""
const chart={name:'a',bounds:[0,50,2,51],projection:'mercator',width:4096,height:3000};
const view=(west,south,east,north,px)=>({west,south,east,north,pxPerLon:px/(east-west)});
let t=M.plan([chart],view(0,50,2,51,4096),1e9);assert.equal(t.length,8*6);assert(t.every(x=>x.level===0));
t=M.plan([chart],view(0,50,2,51,1000),1e9);assert(t.every(x=>x.level===2));assert.equal(t.length,4);
/* Panning asks for the same tiles where the views overlap. */
const a=M.plan([chart],view(.2,50.2,.7,50.5,1000),1e9).map(x=>x.key),b=M.plan([chart],view(.3,50.2,.8,50.5,1000),1e9).map(x=>x.key);
assert(b.filter(k=>a.includes(k)).length>=b.length/2);
/* The budget lowers the size; it never drops part of the view. */
t=M.plan([chart],view(0,50,2,51,4096),2e6);assert(t.reduce((n,x)=>n+x.width*x.height,0)<=2e6);assert.equal(t[t.length-1].right,4096);
/* A chart hidden under a more detailed one is not loaded. */
const detail={...chart,name:'b'};assert(M.plan([chart,detail],view(.2,50.2,.7,50.5,1000),1e9).every(x=>x.chart===detail));
assert.equal(M.plan([chart],view(5,50,6,51,1000),1e9).length,0);
assert(Math.abs(M.latAt(chart,0)-51)<1e-9&&Math.abs(M.latAt(chart,3000)-50)<1e-9&&M.latAt(chart,1500)>50.5);
const small=M.smallest(chart),s=M.standIn(M.tile(chart,1,2,1),new Set([small.key]));
assert.equal(s.tile.key,small.key);assert.deepEqual([s.sx,s.sy,s.sw,s.sh],[256,128,128,128]);""")

    def test_point_chart(self):
        self.node("point_chart.js", r"""
const n=(a,b)=>M.niceScale(a,b).ticks;
assert.deepEqual(n(0,1.3),[0,.5,1,1.5]);assert.deepEqual(n(0,17),[0,5,10,15,20]);assert.deepEqual(n(0,0),[0,.1]);assert.deepEqual(n(1003,1011),[1002,1004,1006,1008,1010,1012]);
const h=3600e3,p=M.pieces([{t:0,v:350},{t:h,v:10},{t:4*h,v:20}],true);
assert.deepEqual(p.map(x=>[x.v1,x.v2,x.wide]),[[350,360,false],[0,10,false],[10,20,true]]);assert.equal(p[0].t2,h/2);
assert.equal(M.direction('currents',225),45);assert.equal(M.direction('wind',225),225);
const row=(hour,values)=>({valid_time:new Date(hour*h).toISOString(),values});
const wind={color:'#111111',rows:[0,1].map(i=>row(i,{wind:{value:10+i,units:'kn',direction_deg:200}}))};
const tide={color:'#222222',rows:[0,1].map(i=>row(i,{currents:{value:1.2,units:'kn',direction_deg:225}}))};
const c=M.build([wind,tide],{width:900,convert:(value,unit)=>({value,unit}),label:String,timeTicks:()=>[0,h],timeLabel:String});
for(const text of ['Wind speed, kn','Wind direction, from','Current speed, kn','Current direction, towards','#111111','#222222'])assert(c.html.includes(text),text);
assert(!c.html.includes('Gust')&&!c.html.includes('NaN'));assert.equal(M.build([{rows:[]}],{width:900}),null);""")

    def test_new_controls_are_present(self):
        page, script = ((WEB / name).read_text(encoding="utf-8") for name in ("index.html", "app.js"))
        for text in ('id="stopLiveExpedition"', "data-station-updates", 'id="overallPanel"',
                     'id="maaeLimit" type="number" min="1" max="180" step="1" value="20"'):
            self.assertIn(text, page)
        for text in ("data-remove=", "maaeLimit:20", "function drawBoat("):
            self.assertIn(text, script)


if __name__ == "__main__":
    unittest.main()
