import math
import unittest
from datetime import datetime, timezone
from pathlib import Path

from nightjar_weather.grib2 import BitReader, Field, GribFile, Grid, _normalise_lon, _time_delta


class GribHelpersTests(unittest.TestCase):
    def test_bit_reader_and_alignment(self):
        reader = BitReader(bytes([0b10101100, 0b11110000]))
        self.assertEqual(reader.read(3), 0b101)
        reader.align_byte()
        self.assertEqual(reader.read(4), 0b1111)

    def test_regular_grid_scan_order(self):
        grid = Grid(0, 6, ni=3, nj=2, lat1=51, lon1=-2, di=1, dj=1, scan_mode=0)
        self.assertEqual(list(grid.coordinates()), [(51, -2), (51, -1), (51, 0), (50, -2), (50, -1), (50, 0)])

    def test_longitude_normalisation(self):
        self.assertEqual(_normalise_lon(359), -1)
        self.assertEqual(_normalise_lon(-2), -2)

    def test_time_units(self):
        self.assertEqual(_time_delta(0, 60).total_seconds(), 3600)
        self.assertEqual(_time_delta(1, 2).total_seconds(), 7200)

    def test_map_layer_returns_decoded_wind_for_selected_valid_time(self):
        valid = datetime(2026, 9, 26, 12, tzinfo=timezone.utc)
        grid = Grid(0, 4, ni=2, nj=2, lat1=51, lon1=-2, lat2=50, lon2=-1,
                    di=1, dj=1, scan_mode=0)
        common = dict(discipline=0, category=2, reference_time=valid,
                      valid_time=valid, forecast_hours=0, level_type=103,
                      level_value=10, grid=grid, data_template=0)
        u = Field(parameter=2, name="U wind component", units="m/s",
                  values=[3, 0, -3, 0], **common)
        v = Field(parameter=3, name="V wind component", units="m/s",
                  values=[4, 4, 4, -4], **common)
        item = GribFile(Path("wind.grib2"), 85, "AROME", valid, [u, v])

        layer = item.map_layer(valid, max_points=2)

        self.assertEqual(layer["kind"], "wind")
        self.assertEqual(layer["valid_time"], valid.isoformat())
        self.assertEqual(layer["point_count"], 2)
        self.assertAlmostEqual(layer["points"][0]["speed_kn"], 9.72, places=2)

    def test_map_layer_falls_back_to_scalar_data(self):
        valid = datetime(2026, 9, 26, 13, tzinfo=timezone.utc)
        grid = Grid(0, 4, ni=2, nj=2, lat1=51, lon1=-2, lat2=50, lon2=-1,
                    di=1, dj=1, scan_mode=0)
        wave = Field(10, 1, 2, "Significant wave height", "m", valid, valid,
                     0, 1, 0, grid, 0, [0.5, 1.0, 1.5, 2.0])
        item = GribFile(Path("wave.grib2"), 512, "Copernicus NWS", valid, [wave])

        layer = item.map_layer(valid)

        self.assertEqual(layer["kind"], "scalar")
        self.assertEqual(layer["parameter"], "Significant wave height")
        self.assertEqual((layer["minimum"], layer["maximum"]), (0.5, 2.0))
