"""v0.7.9: chart preparation, UKV area, boat track, page reload, GRIB2 5.2 and simulated live input."""
import math
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import tracemalloc
import unittest
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

import test_v077
import test_v078
from nightjar_weather import kap, ukv
from nightjar_weather.chart_tiles import ChartPreparer
from nightjar_weather.live_expedition import LiveExpedition
from nightjar_weather.server import Handler, Server, track_segments
from nightjar_weather.storage import Observation, Store
from test_stage3 import FakeForecast
from test_v077 import CODES, WITH_GAPS, complex_sections

UTC = timezone.utc
NOW = datetime(2026, 12, 24, 12, tzinfo=UTC)


def wait_for(condition, seconds=15):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(.02)
    return False


class PackingTests(test_v077.Base):
    decoders, decode = test_v077.DecoderTests.decoders, test_v077.DecoderTests.decode

    def test_complex_packing_without_spatial_differencing(self):
        self.decode(complex_sections(CODES, 0, 0), CODES)
        for mode in (1, 2):
            self.decode(complex_sections(WITH_GAPS, mode, 0), WITH_GAPS)


class ChartPreparerTests(test_v077.Base):
    def charts(self, *names, size=(600, 500)):
        paths = [self.tmp / f"{name}.kap" for name in names]
        for path in paths:
            test_v078.write_chart(path, *size)
        return paths

    def preparer(self, **options):
        (self.tmp / "cache").mkdir(exist_ok=True)
        preparer = ChartPreparer(self.tmp / "cache", **options)
        self.addCleanup(preparer.stop)
        return preparer

    def test_charts_are_prepared_in_separate_processes(self):
        first, second = self.charts("a", "b")
        preparer = self.preparer(workers=2)
        self.assertIsNone(preparer.get(first))
        self.assertIsNone(preparer.get(second))
        self.assertTrue(wait_for(lambda: preparer.get(first) and preparer.get(second), 40))
        self.assertTrue(preparer._processes)
        self.assertEqual(test_v078.png_pixels(preparer.get(first).read(0, 0, 0))[:2], (512, 500))

    def test_helpers_end_if_the_app_is_killed(self):
        script = self.tmp / "app.py"
        script.write_text("""
import os, sys, time
from pathlib import Path
from nightjar_weather.chart_tiles import ChartPreparer
if __name__ == "__main__":
    preparer, chart = ChartPreparer(Path(sys.argv[1]) / "cache", workers=1), Path(sys.argv[1]) / "a.kap"
    while preparer.get(chart) is None:
        time.sleep(.05)
    # The helper inherits this pipe, so it stays open for as long as a helper lives.
    print("ready", len(preparer._pool._processes), flush=True)
    time.sleep(60)
""")
        self.charts("a")
        (self.tmp / "cache").mkdir()
        environment = dict(os.environ, PYTHONPATH=str(Path(kap.__file__).parents[1]))
        process = subprocess.Popen([sys.executable, str(script), str(self.tmp)], stdout=subprocess.PIPE,
                                   text=True, env=environment)
        self.assertEqual(process.stdout.readline().split(), ["ready", "1"])
        process.kill()
        process.wait()
        reader = threading.Thread(target=process.stdout.read, daemon=True)
        reader.start()
        reader.join(20)
        self.assertFalse(reader.is_alive())
        process.stdout.close()

    def test_charts_on_screen_come_before_the_background(self):
        paths = self.charts("a", "b", "c", "d")
        started, gate = [], threading.Event()

        def build(path, _cache):
            started.append(path.stem)
            gate.wait(5)

        with mock.patch("nightjar_weather.chart_tiles.build_tiles", build), \
                mock.patch("nightjar_weather.chart_tiles.shutil.disk_usage", return_value=mock.Mock(free=1 << 40)):
            preparer = self.preparer(workers=1, processes=False)
            preparer.prepare(paths[:3])
            self.assertTrue(wait_for(lambda: started))
            preparer.get(paths[3])
            gate.set()
            self.assertTrue(wait_for(lambda: len(started) == 4))
        self.assertEqual(started, ["a", "d", "b", "c"])

    def test_low_disk_space_stops_only_the_background(self):
        on_screen, other = self.charts("a", "b")
        with mock.patch("nightjar_weather.chart_tiles.shutil.disk_usage", return_value=mock.Mock(free=1)):
            preparer = self.preparer(workers=1, processes=False)
            preparer.prepare([other])
            preparer.get(on_screen)
            self.assertTrue(wait_for(lambda: preparer.get(on_screen)))
            self.assertIsNone(kap.ready_tiles(other, self.tmp / "cache"))

    def test_a_bad_chart_is_reported_and_can_be_tried_again(self):
        bad = self.tmp / "bad.kap"
        bad.write_bytes(b"not a chart")
        errors = []
        preparer = self.preparer(workers=1, on_error=lambda name, exc: errors.append(name))
        for attempt in (1, 2):
            self.assertIsNone(preparer.get(bad))
            self.assertTrue(wait_for(lambda: len(errors) == attempt, 30))
            with self.assertRaises(kap.KapError):
                preparer.get(bad)


class UkvAreaTests(unittest.TestCase):
    def test_area_follows_the_map_view(self):
        self.assertEqual(ukv.download_area(), (-12.0, 47.0, 4.0, 56.0))
        self.assertEqual(ukv.download_area([-40, 20, 40, 80]), (-12.0, 47.0, 4.0, 56.0))
        west, south, east, north = ukv.download_area([-2.013, 50.413, -.81, 51.001])
        self.assertTrue(west <= -2.013 < west + ukv.DLON and east - ukv.DLON < -.81 <= east)
        self.assertTrue(south <= 50.413 < south + ukv.DLAT and north - ukv.DLAT < 51.001 <= north)
        west, south, east, north = ukv.download_area([-1.31, 50.75, -1.30, 50.76])
        self.assertGreaterEqual(min(east - west, north - south), ukv.MINIMUM_SPAN - 1e-6)
        for bounds in ([5, 50, 8, 52], [-3, 30, 0, 40], [1, 50, 0, 51], [math.nan, 50, 0, 51]):
            with self.assertRaises(ValueError):
                ukv.download_area(bounds)

    def remote(self, content, ranges=True):
        requests = []

        def fetch(_url, _attempts=3, part=None):
            requests.append(part)
            return (content[part[0]:part[1]], part[0], len(content)) if ranges else (content, 0, len(content))
        patch = mock.patch.object(ukv, "_fetch", fetch)
        patch.start()
        self.addCleanup(patch.stop)
        return ukv.RemoteFile("x"), requests

    def test_only_requested_blocks_are_downloaded(self):
        content = bytes(index * 7 % 251 for index in range(ukv.BLOCK * 9 + 100))
        remote, requests = self.remote(content)
        remote.need([(ukv.BLOCK * 3 + 5, ukv.BLOCK * 5), (len(content) - 10, len(content) + 50)])
        self.assertEqual(requests[1:], [(ukv.BLOCK * 3, ukv.BLOCK * 5), (ukv.BLOCK * 9, len(content))])
        remote.seek(ukv.BLOCK * 4 - 20)
        self.assertEqual(remote.read(40), content[ukv.BLOCK * 4 - 20:ukv.BLOCK * 4 + 20])
        self.assertEqual(len(requests), 3)
        remote.seek(-30, 2)
        self.assertEqual(remote.read(), content[-30:])
        remote.seek(ukv.BLOCK * 7)
        self.assertEqual(remote.read(3), content[ukv.BLOCK * 7:ukv.BLOCK * 7 + 3])
        self.assertEqual(remote.downloaded, ukv.BLOCK * 4 + 100)

    def test_a_server_that_sends_the_whole_file_still_works(self):
        content = bytes(range(256)) * 1000
        remote, requests = self.remote(content, ranges=False)
        remote.seek(200_000)
        self.assertEqual(remote.read(50), content[200_000:200_050])
        self.assertEqual(len(requests), 1)


class TrackTests(test_v077.Base):
    def test_line_is_broken_at_gaps_and_jumps(self):
        def points(*rows):
            return [((NOW + timedelta(minutes=minute)).isoformat(), lat, lon) for minute, lat, lon in rows]
        moving = [(minute, 50 + minute * .002, -1.3) for minute in range(5)]
        self.assertEqual(track_segments(points(*moving)), [[[-1.3, 50 + minute * .002] for minute in range(5)]])
        self.assertEqual([len(line) for line in track_segments(points(*moving, (60, 50.1, -1.3), (61, 50.102, -1.3)))],
                         [5, 2])
        self.assertEqual([len(line) for line in track_segments(points(*moving, (5, 40, 20), (6, 40.002, 20)))], [5, 2])
        # A boat at its berth makes no line, and close points are left out.
        self.assertEqual(track_segments(points((0, 50, -1.3), (1, 50.00001, -1.3)))[0][0], [-1.3, 50])
        self.assertEqual(track_segments([]), [])

    def test_track_needs_no_wind_and_is_thinned(self):
        store = Store(self.tmp / "track.db")
        self.addCleanup(store.close)
        live = LiveExpedition(store)
        live.config["input_format"] = "expedition_magnetic"
        message = test_v077.ExpeditionFormatTests.message
        with mock.patch("nightjar_weather.live_expedition.datetime", wraps=datetime) as clock:
            for second in range(0, 60, 2):
                clock.now.side_effect = lambda _zone=None, at=NOW + timedelta(seconds=second): at
                live._record_line(message(f"#0,48,{50 + second * .0001:.5f},49,-1.3"))
        rows = store.boat_track(1, NOW + timedelta(minutes=2))
        self.assertEqual([row[0][17:19] for row in rows], ["00", "10", "20", "30", "40", "50"])
        self.assertEqual(store.latest(48, now=NOW), [])

    def test_older_readings_supply_the_track_and_one_reading_a_minute_is_scored(self):
        app = self.app()
        good, poor = (FakeForecast(self.tmp / name, [NOW - timedelta(hours=1), NOW], speed=speed) for name, speed in (("a", 11.0), ("b", 13.0)))
        good.model, poor.model = "Good", "Poor"
        app.files.update({str(item.path): item for item in (good, poor)})
        app.store.add_observations([
            Observation("Expedition", "EXPEDITION_BOAT", "Boat", (NOW - timedelta(seconds=second)).isoformat(),
                        50 + second * .00005, -3.0, wind_speed_kn=10.0 if second % 60 in (0, 1) else 30.0,
                        wind_direction_deg=250.0, quality="expedition-live-expedition_gwd_gws")
            for second in range(1, 601)])
        self.assertEqual(sum(len(line) for line in app.boat_track(24, NOW)["segments"]), 10)
        boat = app.overall_agreement(3, now=NOW, mae_limit_kn=5)["boat"]
        self.assertEqual((boat["readings"], boat["common_readings"]), (10, 10))
        self.assertEqual([(item["model"], item["speed"], item["direction"], item["agreement"], item["reading_count"])
                          for item in boat["models"]], [("Good", 80.0, 100.0, 90.0, 10), ("Poor", 40.0, 100.0, 70.0, 10)])


class ReloadTests(test_v077.Base):
    def serve(self):
        app = self.app()
        server = Server(("127.0.0.1", 0), Handler, app)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(server.server_close)
        for patch in (mock.patch.object(Handler, "log_message"),
                      mock.patch.object(Server.stop_unless_reopened, "__defaults__", (.4,))):
            patch.start()
            self.addCleanup(patch.stop)
        return server, thread

    def request(self, server, path, data=None):
        with urllib.request.urlopen(f"http://127.0.0.1:{server.server_port}{path}", data) as response:
            return response.read()

    def test_app_stops_after_the_page_closes(self):
        server, thread = self.serve()
        self.request(server, "/api/page-closed", b"")
        thread.join(5)
        self.assertFalse(thread.is_alive())
        self.assertTrue(server.app.stop_event.is_set())

    def test_app_carries_on_after_a_reload(self):
        server, thread = self.serve()
        self.request(server, "/api/page-closed", b"")
        time.sleep(.15)
        self.request(server, "/index.html")
        time.sleep(.6)
        self.assertTrue(thread.is_alive())
        server.shutdown()


class SimulatedInputTests(test_v077.Base):
    message = staticmethod(test_v077.ExpeditionFormatTests.message)

    def live(self, **config):
        store = Store(self.tmp / "live.db")
        self.addCleanup(store.close)
        live = LiveExpedition(store)
        self.addCleanup(live.stop)
        live.configure({"enabled": True, **config})
        return live, store

    def test_tcp_input_reconnects_and_never_sends(self):
        with socket.create_server(("127.0.0.1", 0)) as listener:
            listener.settimeout(10)
            live, store = self.live(mode="tcp_client", host="127.0.0.1", port=listener.getsockname()[1],
                                    input_format="expedition_true")
            whole = (self.message("#0,48,50.77,49,-1.32") + "\r\n" + self.message("#0,94,201.9,95,13.5") + "\r\n").encode()
            for connection in range(2):
                peer, _address = listener.accept()
                with peer:
                    peer.settimeout(.2)
                    peer.sendall(whole[:30])  # A message can arrive in pieces.
                    time.sleep(.05)
                    peer.sendall(whole[30:])
                    self.assertTrue(wait_for(lambda: live.status.observations == connection + 1))
                    with self.assertRaises(TimeoutError):
                        peer.recv(1)
            self.assertTrue(wait_for(lambda: live.status.reconnects >= 1))
        self.assertEqual({(row["wind_speed_kn"], row["wind_direction_deg"]) for row in store.latest(1)}, {(13.5, 201.9)})

    def test_log_input_follows_new_rows_and_leaves_the_file_alone(self):
        log = self.tmp / "log.csv"
        days = (datetime.now(UTC) - datetime(1899, 12, 30, tzinfo=UTC)).total_seconds() / 86400
        log.write_text(f"h1\nh2\nh3\n0,{days - .001:.8f},48,50.77,49,-1.32,94,201.9,95,13.5\n")
        live, store = self.live(mode="logfile", path=str(log), input_format="legacy")
        self.assertTrue(wait_for(lambda: live.status.observations == 1))
        with log.open("a") as handle:
            handle.write(f"0,{days:.8f},95,15.25\n")
        content = log.read_bytes()
        self.assertTrue(wait_for(lambda: live.status.observations == 2))
        self.assertEqual([(row["wind_speed_kn"], row["wind_direction_deg"]) for row in store.latest(1)],
                         [(13.5, 201.9), (15.25, 201.9)])
        self.assertEqual(log.read_bytes(), content)

    def test_waypoint_messages_arrive_over_udp(self):
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            port = probe.getsockname()[1]
        live, _store = self.live(mode="udp_listener", host="127.0.0.1", port=port, input_format="n2k_digital_yacht")
        self.assertTrue(wait_for(lambda: live.status.state == "listening"))
        yacht = test_v077.BoatTests.yacht
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sender:
            for line in (yacht(129284, test_v077.BoatTests.WAYPOINT), yacht(129301, bytes.fromhex("0184610100f208000000"))):
                sender.sendto((line + "\r\n").encode(), ("127.0.0.1", port))
        self.assertTrue(wait_for(lambda: "wp_time_to_mark_s" in live.public_status()["values"]))
        values = live.public_status()["values"]
        self.assertAlmostEqual(values["wp_distance_nm"], 1.0)
        self.assertAlmostEqual(values["wp_time_to_mark_s"], 90.5)

    def test_memory_is_steady_over_a_long_session(self):
        """Eight simulated hours at four messages a second, with nothing written to disk."""
        live = LiveExpedition(mock.Mock(add_observations=lambda rows: None, add_track_point=lambda *point: None))
        live.config["input_format"] = "expedition_true"
        used, count = [], 115_200
        tracemalloc.start()
        self.addCleanup(tracemalloc.stop)
        now = [0.0]  # A plain function: a mock would record every call and use memory itself.
        with mock.patch("nightjar_weather.live_expedition.time.monotonic", lambda: now[0]):
            for number in range(0, count, 4):
                now[0] = number / 4
                live._record_line(self.message(
                    f"#0,48,{50 + number * 1e-7:.6f},49,-1.3,94,{number % 360},95,{12 + 5 * math.sin(number / 500):.3f}"))
                if number in (count // 4, count - 4):
                    live._calculated_gust()
                    used.append(tracemalloc.get_traced_memory()[0])
        self.assertEqual(live.status.messages, count // 4)
        self.assertLess(used[1] - used[0], 200_000)


@unittest.skipUnless(shutil.which("node"), "Node is not installed")
class ScriptTests(unittest.TestCase):
    node = test_v078.ScriptTests.node

    def test_sharp_tiles_near_the_centre_load_first(self):
        self.node("basemap_tiles.js", r"""
const chart=(name,bounds)=>({name,bounds,projection:'mercator',width:4096,height:4096});
const broad=chart('broad',[-1,49,3,53]),detail=chart('detail',[0,50,1,50.6]),view={west:-.2,south:49.9,east:1.2,north:50.7,pxPerLon:2000};
const tiles=M.plan([broad,detail],view,1e9),order=M.order(tiles,view),keys=order.map(x=>x.key);
assert.equal(new Set(keys).size,keys.length);assert(tiles.every(x=>keys.includes(x.key)));
assert(order[0].chart===detail&&order[0].level<=1);
assert.deepEqual(order.slice(-2).map(x=>x.key).sort(),[M.smallest(broad),M.smallest(detail)].map(x=>x.key).sort());
/* Over budget, the broad chart loses size before the detailed one. */
const level=(list,c)=>Math.max(...list.filter(x=>x.chart===c).map(x=>x.level)),size=list=>list.reduce((n,x)=>n+x.width*x.height,0);
const wide={...view,pxPerLon:4096},full=M.plan([broad,detail],wide,1e9),less=M.plan([broad,detail],wide,size(full)-1);
assert(level(less,broad)>level(full,broad));assert.equal(level(less,detail),level(full,detail));
assert.deepEqual(M.plan([],view,1),[]);assert.deepEqual(M.order([],view),[]);""")


if __name__ == "__main__":
    unittest.main()
