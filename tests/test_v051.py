from support import TemporaryDirectory
import unittest
from pathlib import Path
from unittest.mock import patch

from nightjar_weather.server import Application


class Version051Tests(unittest.TestCase):
    def test_startup_never_scans_configured_grib_directory(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            gribs = root / "gribs"
            gribs.mkdir()
            app = Application(root / "state")
            app.store.set_setting("grib_folder", str(gribs))
            with patch.object(app, "scan_folder") as scan:
                app._startup_load()
            scan.assert_not_called()
            status = app.status()
            self.assertEqual(status["grib_folder_scan"]["mode"], "manual")
            self.assertFalse(status["grib_folder_scan"]["automatic"])

    def test_tile_selection_fills_view_with_adjacent_different_scales(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            charts = root / "charts"
            charts.mkdir()
            app = Application(root / "state")
            cache_key = str(charts.resolve())
            west = {"name": "west.kap", "bounds": [-2.0, 50.0, -1.0, 51.0],
                    "projection": "mercator", "scale": 10000, "attribution": "test"}
            east = {"name": "east.kap", "bounds": [-1.0, 50.0, 0.0, 51.0],
                    "projection": "mercator", "scale": 11000, "attribution": "test"}
            app._basemap_index[cache_key] = {
                "files": ["west.kap", "east.kap"], "tiles": [west, east],
                "skipped": [], "entries": {}, "reused_count": 2,
                "reindexed_count": 0,
            }
            app.store.set_setting("basemap_folder", str(charts))
            app.store.set_setting("basemap_select_all", True)
            app.store.set_setting("basemap_enabled", True)
            app.store.set_setting("basemap_analysis_bounds", [-2.0, 50.0, 0.0, 51.0])
            payload = app.basemap_tiles([-2.0, 50.0, 0.0, 51.0], 10000 / 3779.53)
            self.assertEqual(payload["visible_total"], 2)
            self.assertEqual({tile["name"] for tile in payload["tiles"]}, {"west.kap", "east.kap"})
            self.assertEqual(payload["selected_coverage_gaps"], [])
            self.assertFalse(payload["fallback_required"])

    def test_replay_ui_is_progressive_black_and_time_controlled(self):
        root = Path(__file__).parents[1]
        page = (root / "src/nightjar_weather/web/index.html").read_text(encoding="utf-8")
        script = (root / "src/nightjar_weather/web/app.js").read_text(encoding="utf-8")
        styles = (root / "src/nightjar_weather/web/styles.css").read_text(encoding="utf-8")
        for element_id in ("replaySpeed", "replayJump", "replayJumpButton"):
            self.assertIn(f'id="{element_id}"', page)
        self.assertIn("points.slice(0,Math.min(points.length,state.replayIndex+1))", script)
        self.assertIn("when-last>=60000", script)
        self.assertIn("drawWindBarb", script)
        self.assertIn("MAP_DATA_COLOR='#000000'", script)
        self.assertIn("from=Number(direction)*Math.PI/180", script)
        self.assertIn("replayTooltip", script)
        self.assertIn("body.left-collapsed .map-column", styles)

    def test_direction_plot_and_delta_have_dedicated_flow_regions(self):
        root = Path(__file__).parents[1]
        page = (root / "src/nightjar_weather/web/index.html").read_text(encoding="utf-8")
        script = (root / "src/nightjar_weather/web/app.js").read_text(encoding="utf-8")
        self.assertIn('id="analysisWindow"', page)
        self.assertIn('class="chart-region direction-region"', page)
        self.assertIn('id="meteogramWindow"', page)
        self.assertNotIn('id="histogram"', page)
        self.assertIn('class="delta-note"', script)

    def test_basemap_is_separate_while_help_and_collection_remain_grouped(self):
        page = (Path(__file__).parents[1] / "src/nightjar_weather/web/index.html").read_text(encoding="utf-8")
        collection = page.index('class="panel-details collection-details"')
        basemap = page.index('id="basemapWindow"')
        supported = page.index('class="help-card"')
        forecast_start = page.index('id="forecastWindow"')
        forecast_end = page.index('</aside>', forecast_start)
        basemap_end = page.index('</aside>', basemap)
        station_start = page.index('id="stationWindow"')
        station_end = page.index('</aside>', station_start)
        self.assertTrue(forecast_start < supported < forecast_end < basemap < basemap_end)
        self.assertTrue(station_start < collection < station_end)


if __name__ == "__main__":
    unittest.main()
