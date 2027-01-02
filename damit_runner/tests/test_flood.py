"""DamIT Runner flood package and model run (no QGIS). The engines are stubbed: no LISFLOOD-FP, ANUGA, HEC-RAS,
Wine or built-in engine run, and subprocess.Popen / os.system fail if anything tries to start a process."""
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    import numpy as np                                    # noqa: F401
    from osgeo import gdal                                # noqa: F401
    HAVE = True
except ImportError:                                       # pragma: no cover - CI without GDAL
    HAVE = False

from damit_runner.core import rundam as RD                # noqa: E402

try:
    import scipy.ndimage                                  # noqa: F401
    HAVE_SCIPY = True
except ImportError:                                       # pragma: no cover
    HAVE_SCIPY = False
try:
    import numpy                                          # noqa: F401
    HAVE_NUMPY = True
except ImportError:                                       # pragma: no cover
    HAVE_NUMPY = False


def _no_process(*a, **k):
    raise AssertionError("a test tried to start a process: {!r}".format(a[:1]))


def _no_network(*a, **k):
    raise AssertionError("a test tried to download: {!r}".format(a[:1]))


class nothing_installed:
    """No LISFLOOD-FP anywhere (no provider setting, NDBREACH_LISFLOOD, PATH or install place), except `which`."""

    def __init__(self, LF, home, settings=None, which=None, environ=None):
        self.LF, self.home, self.settings, self.which = LF, home, settings or {}, which or {}
        self.environ = environ or {}

    def __enter__(self):
        LF = self.LF
        real = LF.find_exe
        self.patches = [
            mock.patch.object(LF, "find_exe", lambda exe, settings=None, environ=None, home=None: real(
                exe, settings=lambda k: self.settings.get(k, ""), environ=self.environ, home=self.home)),
            mock.patch.object(LF, "SYSTEM_GLOBS", ()),
            mock.patch.object(shutil, "which", lambda name, *a, **k: self.which.get(name))]
        for p in self.patches:
            p.start()
        return self

    def __exit__(self, *a):
        for p in reversed(self.patches):
            p.stop()
        return False


@unittest.skipUnless(HAVE, "numpy and GDAL needed")
class ToeBand(unittest.TestCase):
    def test_band(self):
        from damit_runner.flood import geom as G
        (lo, hi), how, known = G.toe_band_for_dam(10.0, 2.0)
        self.assertEqual((lo, hi), (5.0, 30.0))
        self.assertTrue(known)
        (lo, hi), how, _ = G.toe_band_for_dam(10.0, None)        # 3:1 when the slope is missing
        self.assertEqual(hi, 40.0)
        self.assertIn("3:1", how)
        (lo, hi), _, _ = G.toe_band_for_dam(60.0, 3.0)           # 240 m -> the 150 m cap
        self.assertEqual(hi, 150.0)
        (lo, hi), _, _ = G.toe_band_for_dam(2.0, 2.0)            # 6 m -> at least 15 m
        self.assertEqual(hi, 15.0)


@unittest.skipUnless(HAVE, "numpy and GDAL needed")
@mock.patch.object(subprocess, "Popen", _no_process)
@mock.patch.object(os, "system", _no_process)
class ModelRun(unittest.TestCase):
    def setUp(self):
        from damit_runner.tests import synth
        from damit_runner.flood import lisflood as LF
        from damit_runner.core import basemap as BM, streamstats as SS
        self.tmp = tempfile.mkdtemp(prefix="damit_flood_")
        self.dem = os.path.join(self.tmp, "dem.tif")
        self.site = synth.make_dem(self.dem)
        self.calls = []
        self.basins = []            # 0.33.1 (#286): the StreamStats basin check is live in run_model; no network here

        def delineate(lon, lat, state=None, **kw):
            self.basins.append((lon, lat, state))
            return {}
        self.patches = [mock.patch.object(LF, "run", synth.stub_lisflood(LF, self.calls)),
                        mock.patch.object(SS, "delineate", delineate),
                        mock.patch.dict(os.environ, {k: "" for k in BM.OFFLINE_ENVS + BM.SUITE_ENVS})]
        for p in self.patches:
            p.start()
        self.h_ft = (self.site["top_m"] - self.site["floor_at_dam"]) / 0.3048

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def params(self, **kw):
        p = dict(dem=self.dem, dam_id="ND99999", height_ft=self.h_ft, storage_acft=500.0,
                 top_ft=self.site["top_m"] / 0.3048, dam_line_lonlat=self.site["line"],
                 reservoir_lonlat=self.site["reservoir"], lisflood_exe="builtin", max_runs=2)
        p.update(kw)
        return p

    def test_run_breach_writes_final_rasters(self):
        from damit_runner.flood import model as M
        out = os.path.join(self.tmp, "run")
        rec = M.run_breach(self.params(), out, log=lambda *_: None)
        self.assertTrue(self.calls)
        self.assertEqual(self.calls[0]["exe"], "builtin")
        for name in ("Depth (Max).tif", "Velocity (Max).tif", "Arrival Time.tif", "WSE (Max).tif", "hmax_ft.tif",
                     "Flood Polygons (Max Depth).geojson", "Flood Extent.geojson", "breach_hydrograph.csv"):
            self.assertTrue(os.path.isfile(os.path.join(out, "outputs", name)), name)
        from damit_runner.flood import breach as BR
        self.assertEqual(rec["hydrograph"]["method"], BR.METHOD_PIPING)
        self.assertIn("Froehlich", rec["hydrograph"]["label"])
        self.assertAlmostEqual(rec["hydrograph"]["starting_wse_ft"], self.site["top_m"] / 0.3048, 2)
        self.assertIn("top of dam", rec["hydrograph"]["rule"])
        self.assertEqual(rec["record_cell_m"], 10.0)
        # the inflow is on the downstream side, inside the toe band (5 m to H x (3 + 1), 3:1 default)
        ix, iy = rec["inflow"]["xy"]
        dx, dy = self.site["dam_xy"]
        dist = abs(iy - dy)
        self.assertLess(iy, dy)
        h_m = self.h_ft * 0.3048
        band = rec["inflow"]["toe_band"]
        self.assertEqual(band["inner_m"], 5.0)
        self.assertAlmostEqual(band["outer_m"], h_m * 4.0, 1)
        self.assertIn("3:1", band["rule"])
        self.assertGreaterEqual(dist, 5.0 - 2.0)
        self.assertLessEqual(dist, band["outer_m"] + 2.0)
        with open(os.path.join(out, "outputs", "units.json")) as fh:
            self.assertEqual(json.load(fh)["depth"], "ft")
        # 0.3.1: run_progress.json, the watcher's mid-run CRS / pass bounds and the completion marker
        with open(os.path.join(out, "run_progress.json"), encoding="utf-8") as fh:
            prog = json.load(fh)
        self.assertTrue(prog["complete"])
        self.assertGreaterEqual(prog["growth_loops_done"], 1)
        self.assertEqual(prog["crs_wkt"], rec["crs_wkt"])
        self.assertGreaterEqual(len(prog["passes"]), len(rec["passes"]))
        last = prog["passes"][-1]
        self.assertEqual(last["bounds"], rec["passes"][-1]["bounds"])
        self.assertTrue(os.path.isdir(os.path.join(out, "model", last["dir"])))
        self.assertFalse(os.path.exists(os.path.join(out, "run_progress.json.tmp")))

    def test_boann_water_over_10_m_deep_is_warned_about(self):
        from damit_runner.flood import lisflood as LF, model as M
        from damit_runner.tests import synth
        for exe, depth, n in (("gpu", 12.0, 1), ("gpu", 9.0, 0), ("builtin", 12.0, 0)):
            logs = []
            with mock.patch.object(LF, "run", synth.stub_lisflood(LF, [], depth)):
                rec = M.run_breach(self.params(lisflood_exe=exe), os.path.join(self.tmp, "deep"), log=logs.append)
            for lines in (rec["warnings"], logs):
                self.assertEqual(sum("Deep water check" in x and "damit_run:batch" in x for x in lines), n, (exe, depth))

    def test_progress_is_written_per_pass_before_the_run_ends(self):
        from damit_runner.flood import model as M
        out = os.path.join(self.tmp, "midrun")
        seen = []
        orig = M.growth_loop

        def spy(*a, **k):
            r = orig(*a, **k)
            with open(os.path.join(out, "run_progress.json"), encoding="utf-8") as fh:
                seen.append(json.load(fh))      # after the loop, before run_report.json / the outputs
            return r
        M.growth_loop = spy
        try:
            M.run_breach(self.params(), out, log=lambda *_: None)
        finally:
            M.growth_loop = orig
        self.assertTrue(seen)
        self.assertFalse(seen[0]["complete"])
        self.assertTrue(seen[0]["crs_wkt"] and seen[0]["passes"])
        self.assertGreaterEqual(seen[0]["growth_loops_done"], 1)

    def test_progress_is_only_written_for_a_model_folder(self):
        from damit_runner.flood import model as M
        d = os.path.join(self.tmp, "scratch", "work")
        os.makedirs(d)
        self.assertIsNone(M.write_progress(d, complete=True))
        self.assertFalse(os.path.exists(os.path.join(self.tmp, "scratch", "run_progress.json")))

    def test_hecras_refused_and_named_exe_must_exist(self):
        from damit_runner.flood import model as M
        from damit_runner.flood import lisflood as LF
        with self.assertRaises(M.RunError):
            M.run_breach(self.params(tier=2), os.path.join(self.tmp, "r2"), log=lambda *_: None)
        with mock.patch.object(shutil, "which", lambda *_: None):
            with self.assertRaises(LF.ModelError):                 # a named LISFLOOD-FP is never replaced
                LF.resolve_exe("lisflood-not-here")
        self.assertEqual(LF.resolve_exe("builtin"), "builtin")

    def test_empty_exe_with_nothing_installed_falls_back_to_builtin(self):
        from damit_runner.flood import model as M
        from damit_runner.flood import lisflood as LF
        logs = []
        with nothing_installed(LF, self.tmp):
            rec = M.run_breach(self.params(lisflood_exe=""), os.path.join(self.tmp, "fb"), log=logs.append)
        self.assertEqual(self.calls[0]["exe"], LF.BUILTIN)
        sel = rec["engine_selection"]
        self.assertTrue(sel["fallback"])
        self.assertEqual(sel["lisflood_exe"], LF.BUILTIN)
        self.assertIn("BUILT-IN engine", sel["warning"])
        self.assertIn(LF.FALLBACK_WARNING, rec["warnings"])
        self.assertIn(LF.FALLBACK_WARNING, logs)
        with open(os.path.join(self.tmp, "fb", "run_report.json")) as fh:
            self.assertTrue(json.load(fh)["engine_selection"]["fallback"])

    def test_installed_lisflood_is_used(self):
        from damit_runner.flood import model as M
        from damit_runner.flood import lisflood as LF
        exe = os.path.join(self.tmp, "bin", "lisflood")
        os.makedirs(os.path.dirname(exe))
        with open(exe, "w") as fh:
            fh.write("#!/bin/sh\n")
        os.chmod(exe, 0o755)
        with nothing_installed(LF, self.tmp, which={"lisflood": exe}):
            rec = M.run_breach(self.params(lisflood_exe=""), os.path.join(self.tmp, "inst"), log=lambda *_: None)
        self.assertEqual(self.calls[0]["exe"], exe)                # the stub ran, not the program
        self.assertFalse(rec["engine_selection"]["fallback"])
        self.assertEqual(rec["engine_selection"]["how"], "PATH (lisflood)")

    def test_run_model_fills_the_dam_folder(self):
        from damit_catalog import catalog as C
        cat = C.load()
        lon, lat = self.site["centre"]
        pkg = RD.package_from_params(cat, {"dam_id": "ND00199", "x": lon, "y": lat, "crs": "EPSG:4326",
                                           "storage_acft": 500.0, "height_ft": self.h_ft,
                                           "top_of_dam_elev_ft": self.site["top_m"] / 0.3048},
                                     "preset", "ND", inputs={"terrain": self.dem})
        dams = os.path.join(self.tmp, "dams")
        dam_dir = os.path.join(dams, "ND00199")
        os.makedirs(dam_dir)
        with open(os.path.join(dam_dir, "dam_line.geojson"), "w") as fh:
            json.dump({"type": "FeatureCollection", "features": [{"type": "Feature", "properties": {},
                       "geometry": {"type": "LineString", "coordinates": [list(c) for c in self.site["line"]]}}]}, fh)
        runs = os.path.join(self.tmp, "runs")
        folder, setup = RD.run_model(pkg, runs, {"LISFLOOD_EXE": "builtin", "MAX_RUNS": 2, "PMF_FT": 1200}, cat,
                                     dams, log=lambda *_: None)
        self.assertEqual(setup["status"], "finished")
        self.assertTrue(setup["model_launched"])
        self.assertEqual(setup["model_dimension"], "2D")
        self.assertEqual(setup["parameters"]["cell_m"], 10.0)
        self.assertEqual(setup["parameters"]["manning"], 0.05)
        self.assertEqual(setup["parameters"]["method"], "piping")
        self.assertTrue(any("PMF_FT" in n for n in setup["parameter_notes"]))
        self.assertEqual(setup["run_notes"], setup["model"]["warnings"])         # 0.3.3: the run's warnings are in the setup too
        for name in ("Depth (Max).tif", "Velocity (Max).tif", "hmax_ft.tif", "Flood Polygons (Max Depth).geojson"):
            self.assertTrue(os.path.isfile(os.path.join(dam_dir, name)), name)
        self.assertTrue(folder.startswith(os.path.join(runs, "ND00199", "run_")))
        with open(os.path.join(folder, RD.RUN_SETUP)) as fh:
            self.assertEqual(json.load(fh)["status"], "finished")
        # 0.33.1 (#286): the StreamStats basin check ran once, on the dam point, for the dam's state (stubbed)
        self.assertEqual(len(self.basins), 1, self.basins)
        self.assertAlmostEqual(self.basins[0][0], lon, 6)
        self.assertAlmostEqual(self.basins[0][1], lat, 6)
        self.assertEqual(self.basins[0][2], "ND")
        with self.assertRaises(RD.RunError):
            RD.run_model(pkg, runs, {"ENGINE": RD.ENGINE_HECRAS}, cat, dams, log=lambda *_: None)
        self.assertEqual(len(self.basins), 1)                    # refused before the check

    def test_defaults_match_damsafety_runner(self):
        from damit_runner.flood import model as M
        want = {"CELL": 10.0, "MANNING": 0.05, "ARRIVAL_FT": 0.1, "EDGE_TOL_FT": 1.0, "LENGTH_MI": 4.0,
                "HALF_WIDTH_MI": 1.0, "STEP_MI": 3.0, "MAX_EXTENT_MI": 20.0, "MAX_RUNS": 6, "DURATION_MAX_HR": 96.0,
                "GRID_REFINE": True, "ANUGA_FINE": 100.0, "ANUGA_COARSE": 1000.0, "ANUGA_NEAR_MI": 1.0,
                "ANUGA_BUFFER": 500.0, "PIPE_FRACTION": 0.5, "PIPE_DIA_FT": 0.5, "KEEP_FILES": True,
                "PRODUCTS": True, "TIER": 0, "METHOD": 0}
        for k, v in want.items():
            self.assertEqual(RD.MODEL_PARAMS[k][1], v, k)
            key = RD.MODEL_PARAMS[k][0]
            if key in M.DEFAULTS and k not in ("METHOD", "TIER"):
                self.assertEqual(M.DEFAULTS[key], v, k)


@unittest.skipUnless(HAVE, "numpy and GDAL needed")
class Screening(unittest.TestCase):
    def setUp(self):
        from damit_runner.tests import synth
        self.synth = synth
        self.tmp = tempfile.mkdtemp(prefix="damit_scr2d_")
        self.dem = os.path.join(self.tmp, "dem.tif")
        self.site = synth.make_dem(self.dem)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_sim(self, factory, **kw):
        from damit_runner.flood import breach as BR, rasters as R, screen as SC
        wkt = R.model_wkt(self.dem, self.site["centre"])
        d = BR.DamData(dam_id="X", dam_height_ft=20.0, storage_top_acft=500.0, top_of_dam_ft=1099.0)
        hy = BR.make_hydrograph(d, BR.METHOD_PIPING)
        ix, iy = self.site["dam_xy"][0], self.site["dam_xy"][1] - 30.0
        p = dict({"dem": self.dem, "grid_m": 20.0, "timeout_s": 60.0}, **kw)
        return SC, wkt, SC.simulate(p, hy.t_s, hy.q_cms, {"inflow_xy": (ix, iy), "downstream": (0.0, -1.0),
                                                           "breach_width_m": 30.0, "vw_m3": 6e5}, wkt,
                                    lambda *_: None, None, engine_factory=factory)

    def test_simulate_and_receptors(self):
        SC, wkt, res = self.run_sim(self.synth.FakeFV)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["cell_m"], 20.0)
        g = res["grid"]
        ix, iy = self.site["dam_xy"][0], self.site["dam_xy"][1] - 30.0
        wet, dry = (ix, iy - 100.0), (ix + 400.0, iy - 100.0)
        h = SC.receptor_hydraulics(res, [wet, dry, (0.0, 0.0)])
        self.assertAlmostEqual(h[0]["depth_ground_ft"], round(1.0 / 0.3048, 2))
        self.assertAlmostEqual(h[0]["velocity_fps"], round(1.5 / 0.3048, 2))
        self.assertEqual(h[1], {"depth_ground_ft": 0.0, "velocity_fps": 0.0, "dv_ft2s": 0.0})
        self.assertIsNone(h[2])
        files = SC.write_rasters(self.tmp, res, wkt)
        for k in ("depth", "velocity", "dv", "arrival"):
            self.assertTrue(os.path.isfile(files[k]))
        self.assertTrue(g.dx == 20.0)

    def test_boann_water_over_10_m_deep_is_noted(self):
        class Deep(self.synth.FakeFV):
            def run(self, *a, **k):
                r = super().run(*a, **k)
                self.hmax *= 12.0
                return dict(r, depth=self.hmax) if r else r
        for factory, engine, n in ((Deep, "gpu", 1), (Deep, "builtin", 0), (self.synth.FakeFV, "gpu", 0)):
            _, _, res = self.run_sim(factory, engine=engine)
            self.assertEqual(sum("Deep water check" in x for x in res["notes"]), n, (factory, engine, res["notes"]))

    def test_time_limit_keeps_partial_maxima(self):
        SC, wkt, res = self.run_sim(self.synth.TimeoutFV)
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res["timed_out"])
        self.assertGreater(float(np.nanmax(res["depth"])), 0.5)
        self.assertTrue(any("partial" in n for n in res["notes"]))

    def test_first_clip_only(self):
        SC, wkt, res = self.run_sim(self.synth.FakeFV, larger_clips=0)
        self.assertEqual(res["larger_clips"], SC.LARGER_CLIPS[0])
        self.assertTrue(math.isclose(res["radius_m"], 1500.0))


def _printed_bdy_times(path):
    """The time column of a LISFLOOD-FP .bdy file, as printed (header: name, then '<n> seconds')."""
    with open(path, encoding="utf-8") as f:
        lines = f.read().splitlines()
    n = int(lines[2].split()[0])
    return [ln.split()[1] for ln in lines[3:3 + n]]


@unittest.skipUnless(HAVE_NUMPY, "numpy needed")
class BdyTimesIncrease(unittest.TestCase):
    """0.6.6: the .bdy times strictly increase at the printed 4 decimals (LISFLOOD-FP stops on 'Time Series invalid
    time values'). DWR-2801 Screener 2026-11-18: 0.55 h = 1980.0000000000002 s and the 30 s grid's 1980 s were both
    written as 1980.0000 (and 1.1 h as 3960.0000)."""

    def assert_increasing(self, t, what):
        printed = ["{:.4f}".format(v) for v in t]
        bad = [(a, b) for a, b in zip(printed, printed[1:]) if not float(b) > float(a)]
        self.assertEqual(bad, [], what)

    def hydro_2801(self):
        import numpy as np
        t_s = np.array([0.0, 0.55, 1.1, 2.0]) * 3600.0
        self.assertNotEqual(t_s[1], 1980.0)                  # the float the old union kept apart from 1980.0
        return t_s, np.array([0.0, 800.0, 300.0, 0.0])

    def test_screen_hydro_055_h(self):
        import numpy as np
        from damit_runner.flood import screen as SC
        t_s, q = self.hydro_2801()
        t, qq = SC._Hydro(t_s, q).resampled(30.0)
        self.assert_increasing(t, "screen _Hydro.resampled")
        self.assertEqual(t[0], 0.0)
        self.assertEqual(t[-1], t_s[-1])
        for b in t_s:                                         # every breakpoint is kept exactly (it holds the peak)
            self.assertIn(b, t)
        self.assertEqual(float(qq.max()), 800.0)
        self.assertEqual(len(t), int(7200 / 30) + 1)          # the grid, with 1980 / 3960 s once each

    def test_screen_hydro_with_start_offset_and_near_duplicates(self):
        import numpy as np
        from damit_runner.flood import screen as SC
        rng = np.random.default_rng(7)
        t_s = np.sort(np.concatenate([[0.0, 7200.0], rng.uniform(0, 7200, 300),
                                      np.arange(0, 7200, 30.0)[1:50] + 3e-5]))
        t_s = np.concatenate([t_s, t_s[100:110] + 1e-4])     # breakpoints closer to each other than 0.002 s
        t_s.sort()
        t, _ = SC._Hydro(t_s + 600.0, np.ones_like(t_s)).resampled(30.0)
        self.assert_increasing(t, "screen with an offset and near-duplicate breakpoints")
        self.assertEqual(t[-1], t_s[-1] + 600.0)

    def test_breach_resampled_055_h_and_long_record(self):
        import numpy as np
        from damit_runner.flood import breach as BR
        from damit_runner.core import breach as CB
        t_s, q = self.hydro_2801()
        rng = np.random.default_rng(11)
        long_t = np.sort(np.concatenate([[0.0], np.arange(1, 6001) * 30.0 + 3e-5, rng.uniform(0, 180000, 200)]))
        long_t = np.sort(np.concatenate([long_t, long_t[500:520] + 5e-4]))
        long_q = np.interp(long_t, [0, 50000, 180030], [0.0, 900.0, 0.0])
        for mod in (BR, CB):
            for tt, qq, what in ((t_s, q, "0.55 h"), (long_t, long_q, "6,000+ breakpoints")):
                h = mod.Hydrograph(t_s=tt, q_cms=qq, method="test")
                t, qr = h.resampled(30.0)
                self.assert_increasing(t, "{} {}".format(mod.__name__, what))
                self.assertAlmostEqual(float(qr.max()), float(qq.max()), places=6)
                self.assertEqual(qr[-1], 0.0)

    def test_written_bdy_file_increases(self):
        import numpy as np
        from damit_runner.flood import lisflood as LF, screen as SC
        from damit_runner.flood.geom import Grid
        t_s, q = self.hydro_2801()
        grid = Grid(np.full((8, 8), 100.0), 0.0, 240.0, 30.0)
        with tempfile.TemporaryDirectory() as d:
            LF.write_inputs(d, grid, grid.xy(4, 4), SC._Hydro(t_s, q), 7200.0, cells=[(4, 4)])
            printed = _printed_bdy_times(os.path.join(d, "run.bdy"))
        self.assertEqual(len(printed), len(set(printed)))
        self.assertIn("1980.0000", printed)
        self.assertIn("3960.0000", printed)
        self.assert_increasing([float(v) for v in printed], "run.bdy")

    def test_an_all_nodata_edge_gets_no_free_line_and_boann_loads_the_deck(self):
        """0.41.1 (desk test on Boann 17.0.4, 2026-12-30): the screening clip is a corridor with NoData outside it,
        so whole sides of the grid are NoData. The deck listed all four sides FREE and Boann stopped the screening
        flood with "run.bci line 3: the N edge line covers no valid edge cell". Such a side now gets no line (a
        wall); a side that is only partly NoData keeps its line."""
        import numpy as np
        from damit_runner.core.metalflood import bc9
        from damit_runner.flood import lisflood as LF, screen as SC
        from damit_runner.flood.geom import Grid
        z = np.full((8, 8), 100.0)
        z[:2, :] = np.nan                      # the north side: all NoData
        z[:, 0] = LF.NODATA                    # the west side: all NoData, given as the NoData value
        z[5:, -1] = np.nan                     # the east side: partly NoData, keeps its line
        grid = Grid(z, 0.0, 240.0, 30.0)
        self.assertEqual(LF.nodata_edge_letters(z), ("N", "W"))
        t_s, q = self.hydro_2801()
        with tempfile.TemporaryDirectory() as d:
            LF.write_inputs(d, grid, grid.xy(4, 4), SC._Hydro(t_s, q), 7200.0, cells=[(4, 4)])
            bci, bdy = os.path.join(d, "run.bci"), os.path.join(d, "run.bdy")
            with open(bci, encoding="utf-8") as f:
                lines = f.read().splitlines()
            self.assertEqual(sorted(ln.split()[0] for ln in lines if ln.endswith("FREE")), ["E", "S"])
            valid = np.isfinite(z) & (z > LF.NODATA + 1)
            g = bc9.Grid(8, 8, 30.0, 0.0, 0.0, valid)
            bc9.load_boundaries(bci, bdy, g)                         # Boann takes the deck
            with open(bci, "a", encoding="utf-8") as f:              # the deck as 0.41.0 wrote it
                f.write("N 0.000 240.000 FREE\n")
            with self.assertRaises(bc9.DeckError) as err:
                bc9.load_boundaries(bci, bdy, g)
            self.assertIn("covers no valid edge cell", str(err.exception))

    def test_a_grid_with_ground_on_every_side_keeps_its_four_free_lines(self):
        import numpy as np
        from damit_runner.flood import lisflood as LF, screen as SC
        from damit_runner.flood.geom import Grid
        grid = Grid(np.full((8, 8), 100.0), 0.0, 240.0, 30.0)
        t_s, q = self.hydro_2801()
        with tempfile.TemporaryDirectory() as d:
            LF.write_inputs(d, grid, grid.xy(4, 4), SC._Hydro(t_s, q), 7200.0, cells=[(4, 4)])
            with open(os.path.join(d, "run.bci"), encoding="utf-8") as f:
                lines = f.read().splitlines()
        self.assertEqual([ln.split()[0] for ln in lines if ln.endswith("FREE")], ["N", "S", "E", "W"])


if __name__ == "__main__":
    unittest.main()
