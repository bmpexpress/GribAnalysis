from support import TemporaryDirectory
import unittest
from pathlib import Path
from nightjar_weather.expedition_log import inspect_expedition_copy


class ExpeditionCopyTests(unittest.TestCase):
    def test_sparse_pair_format(self):
        text = "!Boat,Utc,Lat,Lon,COG,SOG\n!boat,0,48,49,50,51\n!v12.6.6\n0,46291.5,48,50.1,49,-1.2,50,180,51,6.2\n"
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "log.csv"; path.write_text(text)
            result = inspect_expedition_copy(path)
            self.assertEqual(result["version"], "v12.6.6")
            self.assertEqual(result["records_scanned"], 1)
            self.assertIn("Lat", result["available_fields"])
