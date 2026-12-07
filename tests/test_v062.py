import re
import unittest
from pathlib import Path

import nightjar_weather


class V062Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = Path(__file__).parents[1]
        cls.page = (cls.root / "src/nightjar_weather/web/index.html").read_text(encoding="utf-8")
        cls.script = (cls.root / "src/nightjar_weather/web/app.js").read_text(encoding="utf-8")
        cls.styles = (cls.root / "src/nightjar_weather/web/styles.css").read_text(encoding="utf-8")

    def test_current_release_supersedes_062_without_regressing_map_first(self):
        self.assertEqual(nightjar_weather.__version__, "0.7.0")
        project = (self.root / "pyproject.toml").read_text(encoding="utf-8")
        self.assertIn('version = "0.7.0"', project)
        current_records = [
            "README.md", "AI_CONTEXT.md", "CHANGELOG.md", "RELEASE_NOTES.md",
            "Known_Issues.md", "V070_VERIFICATION.md", "docs/ARCHITECTURE.md",
            "docs/DECISIONS.md", "docs/REQUIREMENTS.md", "docs/TEST_PLAN.md",
            "docs/USER_GUIDE.md",
        ]
        for name in current_records:
            current_header = "\n".join((self.root / name).read_text(encoding="utf-8").splitlines()[:12])
            self.assertIn("0.7.0", current_header, name)

    def test_workspace_starts_with_map_and_closed_popup_windows(self):
        self.assertIn('class="workspace" aria-label="Nightjar map workspace"', self.page)
        windows = re.findall(r'<(?:aside|section) id="([^"]+Window)" class="app-window[^"]*"[^>]* hidden>', self.page)
        self.assertEqual(set(windows), {"forecastWindow", "basemapWindow", "sourceWindow", "replayWindow", "stationWindow", "liveWeatherWindow", "analysisWindow", "meteogramWindow", "settingsWindow"})
        self.assertIn(".workspace{position:relative;display:block!important", self.styles)
        self.assertIn(".map-card{width:100%;height:100%", self.styles)

    def test_overlay_controls_are_edge_docked_and_minimisable(self):
        self.assertIn('id="layerPanel" class="layer-panel minimized"', self.page)
        self.assertIn('id="toggleLayerPanel"', self.page)
        self.assertIn(".layer-panel{position:absolute", self.styles)
        self.assertIn("right:14px", self.styles)
        self.assertIn("function toggleLayerPanel", self.script)

    def test_live_table_meteogram_and_direction_have_separate_windows_or_regions(self):
        live_start = self.page.index('id="liveWeatherWindow"')
        live_end = self.page.index('</section>', live_start)
        meteogram_start = self.page.index('id="meteogramWindow"')
        direction_start = self.page.index('class="chart-region direction-region"')
        self.assertTrue(live_start < self.page.index('id="stationList"') < live_end)
        self.assertGreater(meteogram_start, direction_start)
        self.assertNotIn('id="histogram"', self.page)
        self.assertNotIn("plotHistogram", self.script)

    def test_scoring_matrix_is_directly_visible_from_toolbar(self):
        self.assertIn('id="openScoring"', self.page)
        self.assertIn('>Scoring matrix</button>', self.page)
        self.assertIn('<option value="ranking">Scoring matrix</option>', self.page)
        self.assertIn('SCORING MATRIX', self.script)
        self.assertIn("$('#openScoring').onclick", self.script)


if __name__ == "__main__":
    unittest.main()