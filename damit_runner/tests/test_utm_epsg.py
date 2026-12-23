"""DamIT Runner 0.33.1 (audit 2026-12-19, #287): the model grid's UTM zone for every US dam.

flood/rasters.utm_wkt chose EPSG 26900 + zone for every northern-hemisphere dam. NAD83 / UTM is EPSG:26901 - 26923
only: for Guam and Saipan (zone 55) that picked EPSG:26955, a NAD83 State Plane zone of a CONUS state, and for the
western Aleutians (zones 59 - 60) another; zones 24 - 28 are unassigned codes. Zones over 23 take WGS 84 / UTM north
(32600 + zone), as core/gdal_io.utm_epsg does. Pure Python: utm_wkt, the function the model calls, is checked with
srs_from stubbed; the GDAL WKT check runs only where GDAL is importable.
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from damit_runner.flood import rasters as R       # noqa: E402
from damit_runner.core import gdal_io             # noqa: E402

try:
    from osgeo import osr                         # noqa: F401
    HAVE_GDAL = True
except ImportError:                               # pragma: no cover - CI without GDAL
    HAVE_GDAL = False

# (place, lon, lat, EPSG the model grid must use)
CASES = (("Absaraka ND", -97.38, 46.99, 26914),
         ("Denver CO", -104.99, 39.74, 26913),
         ("Eastport ME", -66.99, 44.90, 26919),
         ("Honolulu HI", -157.86, 21.31, 26904),
         ("Attu AK (zone 1, west of the antimeridian)", -179.5, 52.9, 26901),
         ("Guam (zone 55)", 144.79, 13.44, 32655),
         ("Saipan MP (zone 55)", 145.75, 15.19, 32655),
         ("Attu AK, east longitude (zone 59)", 173.18, 52.83, 32659),
         ("Shemya AK (zone 60)", 174.11, 52.72, 32660),
         ("Pago Pago AS (south)", -170.70, -14.28, 32702))


class UtmEpsg(unittest.TestCase):
    def test_every_us_place_gets_a_utm_code(self):
        for place, lon, lat, want in CASES:
            got = R.utm_epsg(lon, lat)
            self.assertEqual(got, want, place)
            # a UTM code, never a NAD83 State Plane zone (26929 - 26998) or an unassigned 26924 - 26928
            self.assertTrue(26901 <= got <= 26923 or 32601 <= got <= 32660 or 32701 <= got <= 32760, (place, got))

    def test_guam_is_not_a_state_plane_zone(self):
        self.assertNotEqual(R.utm_epsg(144.79, 13.44), 26955)

    def test_same_rule_as_the_ported_engine(self):
        for _place, lon, lat, _want in CASES:
            self.assertEqual(R.utm_epsg(lon, lat), gdal_io.utm_epsg(lon, lat))

    def test_antimeridian_is_zone_60(self):
        self.assertEqual(R.utm_epsg(180.0, 52.0), 32660)
        self.assertEqual(R.utm_epsg(-180.0, 52.0), 26901)

    def test_unreadable_point_is_refused(self):
        with self.assertRaises(ValueError):
            R.utm_epsg(float("nan"), 13.0)

    def test_utm_wkt_asks_gdal_for_the_utm_code(self):
        """The model grid comes from utm_wkt (flood/model.py). Whatever it computes inside, the code it hands
        srs_from must be the UTM one for every case; no GDAL (srs_from stubbed), so the numpy tier runs it."""
        asked = []

        class Srs:
            def __init__(self, text):
                self.text = text

            def ExportToWkt(self):
                return "PROJCS[{}]".format(self.text)

        def srs_from(text):
            asked.append(text)
            return Srs(text)
        with mock.patch.object(R, "srs_from", srs_from):
            for place, lon, lat, want in CASES:
                self.assertEqual(R.utm_wkt(lon, lat), "PROJCS[EPSG:{}]".format(want), place)
        self.assertEqual(asked, ["EPSG:{}".format(c[3]) for c in CASES])

    @unittest.skipUnless(HAVE_GDAL, "GDAL needed")
    def test_wkt_names_the_utm_zone(self):
        for place, lon, lat, _want in CASES:
            wkt = R.utm_wkt(lon, lat)
            zone = "UTM zone {}{}".format(min(60, max(1, int((lon + 180.0) // 6.0) + 1)), "S" if lat < 0 else "N")
            self.assertIn(zone, wkt, place)
            self.assertNotIn("State Plane", wkt, place)
            self.assertNotIn("StatePlane", wkt, place)


if __name__ == "__main__":
    unittest.main()
