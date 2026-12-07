"""DamIT works in every state: North Dakota's elevation rules apply only to a dam in North Dakota.

2026-12-07 CRS and units review. DamIT's ported datum and DEM-unit checks carried North Dakota's
ground as absolute rules: 0 - 500 ft was "a local datum", a top of dam outside 500 - 3,600 ft was
"outside North Dakota's range", and a DEM whose median was under 100 m or over 1,200 m stopped the
run. All three are wrong on the Gulf coast or in Colorado. The bundled VERTCON grid was North
Dakota's only, so a dam elsewhere was not shifted from NGVD29 unless PROJ's grid file was installed.

Pure Python + numpy; no QGIS, no GDAL call.
"""
import unittest

from damit_runner.compat import vdatum as VD
from damit_runner.compat import vertcon_conus
from damit_runner.core import gdal_io, vdatum_run

ABSARAKA = (-97.38, 46.99)          # North Dakota
DENVER = (-104.99, 39.74)           # Colorado, about 5,280 ft
NEW_ORLEANS = (-90.07, 29.95)       # Louisiana, about sea level
# NAVD88 - NGVD29 (m) from PROJ's vgridshift on us_noaa_vertcon{w,c,e}.tif
PROJ_VALUES = ((ABSARAKA, 0.33058), (DENVER, 0.91763), (NEW_ORLEANS, -0.06219),
               ((-84.38, 43.81), -0.16966), ((-121.49, 38.58), 0.77350))


class Base(unittest.TestCase):
    def tearDown(self):                 # the North Dakota rules are the module's resting state
        VD.set_region(None, None)
        gdal_io.set_ground_region(None, None)


class VertconGrid(Base):
    def test_matches_proj(self):
        for (lon, lat), want in PROJ_VALUES:
            self.assertAlmostEqual(vertcon_conus.shift_m(lon, lat), want, places=3)

    def test_none_outside_the_lower_48(self):
        for lon, lat in ((-150.0, 61.0), (-97.0, 51.0), (-97.0, 23.0), (float("nan"), 40.0)):
            self.assertIsNone(vertcon_conus.shift_m(lon, lat))

    def test_north_dakota_still_uses_its_own_grid(self):
        s, method = VD.shift_m(*ABSARAKA, use_pyproj=False)
        self.assertEqual(method, VD.METHOD_GRID)
        self.assertAlmostEqual(s, vertcon_conus.shift_m(*ABSARAKA), places=4)   # the same NOAA nodes

    def test_other_states_are_shifted_without_pyproj(self):
        s, method = VD.shift_m(*DENVER, use_pyproj=False)
        self.assertEqual(method, VD.METHOD_CONUS)
        self.assertAlmostEqual(s, 0.91763, places=3)
        s, method = VD.shift_m(-150.0, 61.0, use_pyproj=False)
        self.assertIsNone(s)


class DatumRules(Base):
    def test_resting_state_is_north_dakota(self):
        self.assertTrue(VD.region_is_nd())
        self.assertTrue(VD.is_local_elev(100.0))
        self.assertEqual(VD.ground_range_ft()[:2], (VD.ND_MIN_FT, VD.ND_MAX_FT))

    def test_north_dakota_dam_keeps_the_local_band(self):
        rec = VD.plan(*ABSARAKA, values={"top_of_dam_ft": 100.0})
        self.assertTrue(rec.get("local"))
        self.assertEqual(rec.get("local_rule"), "0-500 ft")
        hit, why = VD.local_check(4000.0)
        self.assertTrue(hit)
        self.assertIn("North Dakota", why)

    def test_low_dam_in_louisiana_is_shifted_not_local(self):
        rec = VD.plan(*NEW_ORLEANS, values={"top_of_dam_ft": 25.0}, use_pyproj=False)
        self.assertFalse(rec.get("local"))
        self.assertTrue(rec["applied"])
        self.assertEqual(rec["method"], VD.METHOD_CONUS)
        self.assertAlmostEqual(rec["shift_ft"], -0.06219 / 0.3048, places=2)
        self.assertFalse(VD.is_local_elev(25.0))
        self.assertEqual(VD.local_check(25.0), (False, ""))

    def test_high_dam_in_colorado_is_real_ground(self):
        rec = VD.plan(*DENVER, values={"top_of_dam_ft": 5400.0}, use_pyproj=False)
        self.assertFalse(rec.get("local"))
        self.assertAlmostEqual(rec["shift_ft"], 0.91763 / 0.3048, places=2)
        self.assertEqual(VD.local_check(5400.0, dem_crest_ft=5402.0, shift_ft=3.0), (False, ""))

    def test_local_datum_outside_north_dakota_is_still_caught_by_the_dem(self):
        VD.set_region(*DENVER)
        hit, why = VD.local_check(100.0, dem_crest_ft=5402.0, shift_ft=3.0)
        self.assertTrue(hit)
        self.assertNotIn("North Dakota", why)
        hit, why = VD.local_check(20000.0)
        self.assertTrue(hit)
        self.assertIn("lower 48", why)

    def test_dem_crest_plausibility_follows_the_region(self):
        fields = {"top_of_dam_ft": {"source": 5400.0}}
        VD.set_region(*ABSARAKA)
        self.assertIn("North Dakota", vdatum_run._dem_units_suspect(5402.0, fields))
        VD.set_region(*DENVER)
        self.assertIsNone(vdatum_run._dem_units_suspect(5402.0, fields))
        self.assertIsNone(vdatum_run._dem_units_suspect(12.0, {"top_of_dam_ft": {"source": 14.0}}))
        self.assertIn("lower 48", vdatum_run._dem_units_suspect(17720.0, fields))   # a metre DEM read as feet twice


class DemUnitGroundCheck(Base):
    def test_north_dakota_as_before(self):
        self.assertEqual(gdal_io.set_ground_region(*ABSARAKA), "North Dakota")
        self.assertIsNone(gdal_io.median_unit_problem(300.0, gdal_io.Z_METERS))
        self.assertIn("North Dakota", gdal_io.median_unit_problem(50.0, gdal_io.Z_METERS))
        self.assertIn("North Dakota", gdal_io.median_unit_problem(1600.0, gdal_io.Z_METERS))
        self.assertIsNotNone(gdal_io.median_unit_problem(300.0, gdal_io.Z_FEET))     # a metre DEM run as Feet

    def test_coastal_and_mountain_dems_run_outside_north_dakota(self):
        self.assertEqual(gdal_io.set_ground_region(*NEW_ORLEANS), "lower 48 states")
        self.assertIsNone(gdal_io.median_unit_problem(3.0, gdal_io.Z_METERS))
        self.assertIsNone(gdal_io.median_unit_problem(-2.0, gdal_io.Z_METERS))
        gdal_io.set_ground_region(*DENVER)
        self.assertIsNone(gdal_io.median_unit_problem(1610.0, gdal_io.Z_METERS))
        self.assertIsNone(gdal_io.median_unit_problem(5280.0, gdal_io.Z_FEET))

    def test_a_units_flip_is_still_caught_where_it_can_be(self):
        gdal_io.set_ground_region(*DENVER)
        problem = gdal_io.median_unit_problem(5280.0, gdal_io.Z_METERS)     # a feet DEM read as metres
        self.assertIn("lower 48", problem)
        self.assertIn("feet", problem)
        self.assertNotIn("North Dakota", problem)

    def test_unreadable_point_keeps_north_dakota(self):
        gdal_io.set_ground_region(*DENVER)
        self.assertEqual(gdal_io.set_ground_region(None, None), "North Dakota")
        self.assertEqual(gdal_io.set_ground_region("x", 40.0), "North Dakota")


if __name__ == "__main__":
    unittest.main()
