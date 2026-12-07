import unittest
from pathlib import Path

from nightjar_weather.live_expedition import LiveExpedition


class MemoryStore:
    def __init__(self):
        self.rows = []

    def add_observations(self, rows):
        self.rows.extend(rows)


class V070Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).parents[1]
        cls.page = (cls.root / "src/nightjar_weather/web/index.html").read_text(encoding="utf-8")
        cls.script = (cls.root / "src/nightjar_weather/web/app.js").read_text(encoding="utf-8")
        cls.styles = (cls.root / "src/nightjar_weather/web/styles.css").read_text(encoding="utf-8")

    def test_tools_are_separate_windows(self):
        for name in ("forecastWindow", "basemapWindow", "liveWeatherWindow", "analysisWindow",
                     "meteogramWindow", "replayWindow", "sourceWindow", "settingsWindow"):
            self.assertIn(f'id="{name}"', self.page)
        self.assertLess(self.page.index('id="forecastWindow"'), self.page.index('id="basemapWindow"'))
        self.assertLess(self.page.index('id="sourceWindow"'), self.page.index('id="replayWindow"'))

    def test_multi_forecast_and_multi_visualisation_controls(self):
        self.assertIn('data-overlay=', self.script)
        self.assertIn("selectedForecasts", self.script)
        self.assertIn("Promise.all(chosen.map", self.script)
        self.assertIn('data-visual-file=', self.script)
        self.assertIn("['heatmap','arrows','barbs']", self.script)

    def test_group_visibility_and_quantitative_legends(self):
        for group in ("wind", "marine", "other"):
            self.assertIn(f'data-category-visible="{group}"', self.page)
        self.assertIn('id="layerLegends"', self.page)
        self.assertIn('function renderLayerLegends', self.script)

    def test_interpolation_is_vector_safe(self):
        self.assertIn('function interpolateAt', self.script)
        self.assertIn('u+=item.point.u_ms*weight', self.script)
        self.assertIn('v+=item.point.v_ms*weight', self.script)
        self.assertNotIn('direction_deg*weight', self.script)

    def test_barb_rounding_has_five_ten_and_fifty_knot_marks(self):
        self.assertIn('Math.round(speed/5)*5', self.script)
        self.assertIn('while(remaining>=50)', self.script)
        self.assertIn('while(remaining>=10)', self.script)
        self.assertIn('if(remaining>=5)', self.script)

    def test_fixed_point_forecast_has_direction_axis(self):
        self.assertIn('0–360°', self.page)
        self.assertIn('row.values.wind?.direction_deg', self.script)
        self.assertIn('[0,90,180,270,360]', self.script)

    def test_live_refresh_and_draggable_scale(self):
        self.assertIn('id="liveRefreshButton"', self.page)
        self.assertIn('id="chartScaleAuto"', self.page)
        self.assertIn("state.chartScale.max", self.script)
        self.assertIn("chartSvg.addEventListener('pointerdown'", self.script)

    def test_expedition_fields_are_exposed_without_inference(self):
        live = LiveExpedition(MemoryStore())
        live._record_line('{"twd": 211, "twd_gust": 226, "tws": 18.2, '
                          '"tws_gust": 25.4, "current_rate": 1.3, "current_set": 94}')
        values = live.public_status()["values"]
        self.assertEqual(values["twd"], 211)
        self.assertEqual(values["twd_gust"], 226)
        self.assertEqual(values["tws_gust"], 25.4)
        self.assertEqual(values["drift"], 1.3)
        self.assertEqual(values["set"], 94)

    def test_expedition_freshness_uses_message_time(self):
        self.assertIn('live.last_message_at', self.script)
        self.assertIn('elapsed>30000', self.script)
        self.assertIn('elapsed>5000', self.script)
        self.assertIn('Expedition STALE', self.script)
        self.assertIn('id="expeditionStatus"', self.page)

    def test_cold_load_resize_state_is_initialized_once(self):
        self.assertEqual(self.script.count('let resizeFrame'), 1)
        self.assertEqual(self.script.count('function resizeVisuals'), 1)
        self.assertLess(self.script.index('let resizeFrame'),
                        self.script.index("if(localStorage.getItem('nightjar:layer-panel')"))


if __name__ == "__main__":
    unittest.main()