"""DamIT Runner 0.33.1 (audit 2026-12-19, #286): the StreamStats DEM-coverage basin check runs on the dam point
model_params() provides.

rundam read params["lon"] / params["lat"], keys that model_params() never sets (the dam point is
params["dam_lonlat"]), so the check, its skip notice and its failure note could never run. No QGIS, no GDAL, no
network: StreamStats is stubbed.
"""
import inspect
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from damit_runner.core import basemap as BM       # noqa: E402
from damit_runner.core import rundam as RD        # noqa: E402
from damit_runner.core import streamstats as SS   # noqa: E402

ABSARAKA = (-97.38, 46.99)


def _basin(lon, lat):
    ring = [[lon - 0.1, lat - 0.1], [lon + 0.1, lat - 0.1], [lon + 0.1, lat + 0.1], [lon - 0.1, lat + 0.1]]
    return {"featurecollection": [[{"name": "globalwatershed",
                                    "feature": {"features": [{"geometry": {"coordinates": [ring]}}]}}]]}


class BasinCheck(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.lines = []

        def delineate(lon, lat, state=None, **kw):
            self.calls.append((lon, lat, state))
            return _basin(lon, lat)
        self.patches = [mock.patch.object(SS, "delineate", delineate),
                        mock.patch.object(SS, "basin_area_sqmi", lambda basin: 12.5),
                        mock.patch.dict(os.environ, {k: "" for k in BM.OFFLINE_ENVS + BM.SUITE_ENVS})]  # online
        for p in self.patches:
            p.start()

    def tearDown(self):
        for p in self.patches:
            p.stop()

    def test_dam_lonlat_drives_the_check(self):
        params = {"dem": "dem.tif", "dam_lonlat": ABSARAKA}
        got = RD.streamstats_basin_check(params, "ND", self.lines.append)
        self.assertEqual(got, "checked")
        self.assertEqual(self.calls, [(ABSARAKA[0], ABSARAKA[1], "ND")])
        self.assertTrue(any(ln.startswith("Basin area ~12.5 sq mi") for ln in self.lines), self.lines)

    def test_no_state_is_said_and_skipped(self):
        params = {"dem": "dem.tif", "dam_lonlat": ABSARAKA}
        got = RD.streamstats_basin_check(params, None, self.lines.append)
        self.assertEqual(got, "skipped")
        self.assertEqual(self.calls, [])
        self.assertTrue(any("StreamStats basin check is skipped" in ln for ln in self.lines), self.lines)

    def test_a_failed_check_is_logged_not_raised(self):
        def boom(lon, lat, state=None, **kw):
            raise OSError("no network")
        with mock.patch.object(SS, "delineate", boom):
            got = RD.streamstats_basin_check({"dem": "dem.tif", "dam_lonlat": ABSARAKA}, "ND", self.lines.append)
        self.assertEqual(got, "checked")
        self.assertTrue(any("failed and was skipped: OSError: no network" in ln for ln in self.lines), self.lines)

    def test_offline_mode_skips_the_check_and_says_so(self):
        """A run that must not ask the internet (the suite's offline switches, core/basemap.offline) does not
        wait on USGS: skipped with a note, delineate never called."""
        for k in BM.OFFLINE_ENVS:
            self.lines[:] = []
            with mock.patch.dict(os.environ, {k: "1"}):
                got = RD.streamstats_basin_check({"dem": "dem.tif", "dam_lonlat": ABSARAKA}, "ND", self.lines.append)
            self.assertEqual(got, "skipped", k)
            self.assertTrue(any("offline mode ({})".format(k) in ln and "basin check is skipped" in ln
                                for ln in self.lines), (k, self.lines))
        self.lines[:] = []
        with mock.patch.dict(os.environ, {"ND_DAM_SUITE": "1"}):
            self.assertEqual(RD.streamstats_basin_check({"dem": "dem.tif", "dam_lonlat": ABSARAKA}, "ND",
                                                        self.lines.append), "skipped")
        self.assertTrue(any("ND_DAM_SUITE" in ln for ln in self.lines), self.lines)
        self.assertEqual(self.calls, [])

    def test_no_dam_point_or_dem_checks_nothing(self):
        self.assertIsNone(RD.streamstats_basin_check({"dem": "dem.tif", "dam_lonlat": None}, "ND", self.lines.append))
        self.assertIsNone(RD.streamstats_basin_check({"dem": None, "dam_lonlat": ABSARAKA}, "ND", self.lines.append))
        self.assertEqual(self.calls, [])
        self.assertEqual(self.lines, [])

    def test_model_params_output_reaches_the_check(self):
        """The defect: the check read keys model_params() never produces. Its real output must drive it."""
        tmp = tempfile.mkdtemp(prefix="damit_basin_")
        self.addCleanup(shutil.rmtree, tmp, True)
        dem = os.path.join(tmp, "dem.tif")
        open(dem, "wb").close()
        pkg = {"dam": {"dam_id": "ND00001", "name": "Test", "height_ft": 20.0, "storage_acft": 100.0,
                       "top_of_dam_elev_ft": 1000.0, "x": ABSARAKA[0], "y": ABSARAKA[1], "crs": "EPSG:4326"},
               "inputs": {"terrain": dem}}
        params, _notes = RD.model_params({}, pkg, None)
        self.assertNotIn("lon", params)                   # the keys the old check read do not exist
        self.assertNotIn("lat", params)
        got = RD.streamstats_basin_check(params, RD.dam_state(pkg, None), self.lines.append)
        self.assertEqual(got, "checked")
        self.assertEqual(self.calls, [(ABSARAKA[0], ABSARAKA[1], "ND")])

    def test_run_model_calls_the_check_with_its_params(self):
        src = inspect.getsource(RD._run_model_claimed)
        self.assertIn("streamstats_basin_check(params, dam_state(pkg, info), log)", src)
        self.assertNotIn('params.get("lon")', src)


if __name__ == "__main__":
    unittest.main()
