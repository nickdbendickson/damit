"""DamIT Runner 0.38.2: the crest burn gets DamIT's data folder.

The fault. algorithms/engine.py asked compat.suitedata for data_folder(), a function DamIT's stand-in for
DamSafety's damsuite.suitedata never had. The AttributeError was swallowed, so RunSettings.crest_burn_data_folder
stayed "" in every DamIT run and core/crestburn.py pick_source could never reach its last two sources: the DEM in
<data folder>/dem, and USGS 3DEP 1 m downloaded into <data folder>/terrain. With the burn on (the default), road
or railway lines given, no crest-burn DEM and a run DEM coarser than 2 m, every run ended "Crest burn is on but
was not applied", and the advice in that warning (set the suite data folder) could not help.

Here, without QGIS and without GDAL:
  * the data folder the engine now asks for (compat.suite_config.data_folder);
  * the engine line itself, read with ast (engine.py imports QGIS; tests/test_qgis_integration.py runs it);
  * what pick_source does with and without a data folder (the case with a real 1 m raster in <data folder>/dem
    needs GDAL and is in tests/test_qgis_integration.py);
  * a run on a computer that cannot download the 1 m tiles: it goes on without the burn and says so, after
    waiting 10 + 30 + 60 s in every read that asks for them (every model pass adds a read, and every run of a
    sensitivity study waits again);
  * the run key, which does not name the data folder, and what Resume then does with a flood that was made
    without the burn (before 0.38.2, or while the tiles could not be downloaded): it is loaded, and the report
    says that it has no raised roads. test_crest_burn_flood_ground.py has the rest of that (DamSafety's tests).

No test touches the network: the download is a function that fails, and the waits are recorded, not slept.

    python3 -m unittest damit_runner.tests.test_crest_burn_data_folder
"""
import ast
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, ROOT)

try:
    import numpy as np
    HAVE = True
except ImportError:                                         # pragma: no cover
    HAVE = False

ENGINE = os.path.join(ROOT, "damit_runner", "algorithms", "engine.py")
COMPAT = os.path.join(ROOT, "damit_runner", "compat")
ROAD = [[(800.0, -900.0), (800.0, 900.0)]]                  # a road across the synthetic valley, below the dam


def _tree(path):
    with open(path, encoding="utf-8") as fh:
        return ast.parse(fh.read(), path)


def _compat_file(module):
    return os.path.join(COMPAT, *module.split(".")) + ".py"


def _top_level_names(path):
    """Functions, classes, assigned and imported names at the top of a module (also inside a top-level
    try / if / with / for, not inside a function or a class)."""
    out = set()

    def take(body):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                out.add(node.name)
            elif isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
                for t in (node.targets if isinstance(node, ast.Assign) else [node.target]):
                    out.update(n.id for n in ast.walk(t) if isinstance(n, ast.Name))
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                out.update((a.asname or a.name).split(".")[0] for a in node.names)
            else:
                for part in ("body", "orelse", "finalbody"):
                    take(getattr(node, part, None) or [])
                for h in getattr(node, "handlers", None) or []:
                    take(h.body)
    take(_tree(path).body)
    return out


def _compat_uses(tree):
    """[(compat module, name used, line)] of engine.py: `from ..compat import M as A` then `A.name`, and
    `from ..compat.M import name`. An alias is followed inside the function that imports it (or the whole
    module for a top-level import). A name the same function first asks for with getattr(A, "name", default)
    is a guarded read (project_only_settings: DamIT has no suite_config.source) and is not listed."""
    out = []
    scopes = [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))]
    for scope in scopes:
        nodes = list(ast.walk(scope))
        if scope is tree:                                   # top level: imports of the module body only
            imports = [n for n in tree.body if isinstance(n, ast.ImportFrom)]
        else:
            imports = [n for n in nodes if isinstance(n, ast.ImportFrom)]
        alias = {}
        for imp in imports:
            if imp.level != 2 or not (imp.module or "").startswith("compat"):
                continue
            if imp.module == "compat":
                for a in imp.names:
                    alias[a.asname or a.name] = a.name
            else:
                out += [(imp.module.split(".", 1)[1], a.name, imp.lineno) for a in imp.names]
        guarded = {(n.args[0].id, n.args[1].value) for n in nodes
                   if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "getattr"
                   and len(n.args) == 3 and isinstance(n.args[0], ast.Name)
                   and isinstance(n.args[1], ast.Constant)}
        for n in nodes:
            if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id in alias \
                    and (n.value.id, n.attr) not in guarded:
                out.append((alias[n.value.id], n.attr, n.lineno))
    return sorted(set(out))


class EngineLine(unittest.TestCase):
    """engine.py cannot be imported without QGIS, so the line is read, not run."""

    def _crest_burn_block(self):
        for node in ast.walk(_tree(ENGINE)):
            if isinstance(node, ast.If) and any(
                    isinstance(c, ast.Constant) and c.value == "CREST_BURN" for c in ast.walk(node.test)):
                return node
        self.fail("engine.py has no `if self.parameterDefinition(\"CREST_BURN\") is not None:` block")

    def test_the_data_folder_call_exists_in_the_module_it_imports(self):
        block = self._crest_burn_block()
        sets = [n for n in ast.walk(block) if isinstance(n, ast.Assign) and any(
            isinstance(t, ast.Attribute) and t.attr == "crest_burn_data_folder" for t in n.targets)]
        self.assertEqual(len(sets), 1, "one line sets st.crest_burn_data_folder")
        calls = [c for c in ast.walk(sets[0].value) if isinstance(c, ast.Call) and
                 isinstance(c.func, ast.Attribute) and isinstance(c.func.value, ast.Name)]
        self.assertEqual(len(calls), 1, "the value is one call on an imported module")
        name, fn = calls[0].func.value.id, calls[0].func.attr
        module = None
        for imp in ast.walk(block):
            if isinstance(imp, ast.ImportFrom) and imp.level == 2 and imp.module == "compat":
                for a in imp.names:
                    if (a.asname or a.name) == name:
                        module = a.name
        self.assertIsNotNone(module, "{} is not imported from ..compat in the crest-burn block".format(name))
        # the fault until 0.38.2 (in the tools since they first loaded, 0.4.1): compat.suitedata.data_folder()
        # did not exist
        self.assertIn(fn, _top_level_names(_compat_file(module)),
                      "damit_runner/compat/{}.py has no {}(): the call raises AttributeError, the except "
                      "around it swallows that, and the crest burn gets no data folder".format(module, fn))
        # and it is DamIT's data folder: DamIT Core's setting, else DAMIT_DATA_FOLDER
        self.assertEqual((module, fn), ("suite_config", "data_folder"))

    def test_every_compat_name_the_engine_uses_exists(self):
        uses = _compat_uses(_tree(ENGINE))
        missing = ["engine.py:{} compat.{}.{}".format(ln, m, n) for m, n, ln in uses
                   if n not in _top_level_names(_compat_file(m))]
        self.assertEqual(missing, [], "names engine.py takes from damit_runner/compat that are not there")
        self.assertIn(("suite_config", "data_folder"), [(m, n) for m, n, _ln in uses])   # the guard sees the line


class DataFolder(unittest.TestCase):
    """What the engine line now asks: DamIT Core's data_folder setting, else DAMIT_DATA_FOLDER, else ""."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="damit_cb_")
        self.settings = os.path.join(self.tmp, "damit_settings.json")
        env = mock.patch.dict(os.environ, {"DAMIT_SETTINGS": self.settings})     # as tests/run_tests.sh does
        env.start()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.addCleanup(env.stop)
        os.environ.pop("DAMIT_DATA_FOLDER", None)

    def _setting(self, folder):
        with open(self.settings, "w", encoding="utf-8") as fh:
            json.dump({"data_folder": folder}, fh)

    def test_nothing_set_is_empty(self):
        from damit_runner.compat import suite_config
        self.assertEqual(suite_config.data_folder(), "")

    def test_environment_variable(self):
        from damit_runner.compat import suite_config
        os.environ["DAMIT_DATA_FOLDER"] = os.path.join(self.tmp, "from_env")
        self.assertEqual(suite_config.data_folder(), os.path.join(self.tmp, "from_env"))

    def test_damit_core_setting_and_it_wins(self):
        from damit_runner.compat import suite_config
        try:
            from damit_core.lib import settings  # noqa: F401
        except ImportError:
            self.skipTest("DamIT Core is not installed beside the Runner: the variable is the only source")
        self._setting(os.path.join(self.tmp, "from_setting"))
        self.assertEqual(suite_config.data_folder(), os.path.join(self.tmp, "from_setting"))
        os.environ["DAMIT_DATA_FOLDER"] = os.path.join(self.tmp, "from_env")
        self.assertEqual(suite_config.data_folder(), os.path.join(self.tmp, "from_setting"))


class _Flat:
    """A run DEM of 10 m pixels: flat ground at 100 m. Too coarse to be the burn's 1 m source."""
    z_to_m = 1.0
    z_note = "metres"
    src_cell_m = 10.0

    def read(self, bounds, cell):
        from damit_runner.core.grid import Grid
        nx = int(round((bounds[2] - bounds[0]) / cell))
        ny = int(round((bounds[3] - bounds[1]) / cell))
        return Grid(np.full((ny, nx), 100.0), bounds[0], bounds[3], cell)


def _no_network(urls):
    def get(url, timeout=60):
        urls.append(url)
        raise OSError("[Errno 11001] getaddrinfo failed")
    return get


@unittest.skipUnless(HAVE, "numpy needed")
class PickSource(unittest.TestCase):
    def setUp(self):
        self.data = tempfile.mkdtemp(prefix="damit_cb_data_")
        self.addCleanup(shutil.rmtree, self.data, True)

    def test_an_empty_data_folder_gives_the_3dep_source(self):
        from damit_runner.compat import services as SV
        from damit_runner.core import crestburn as cb
        src, note = cb.pick_source("", _Flat(), "EPSG:26914", data_folder=self.data)
        self.assertIsInstance(src, cb.ThreeDepSource)
        self.assertEqual((note, src.label, src.data_folder), (cb.SRC_3DEP, cb.SRC_3DEP, self.data))
        self.assertIs(src.http_get, SV.urllib_get)          # DamIT's own fetch, through the system proxy
        self.assertEqual(src.service["id"], "usgs_3dep_image")
        self.assertEqual(os.listdir(self.data), [])         # picking the source downloads and writes nothing
        urls = []
        given = _no_network(urls)
        src, _note = cb.pick_source("", _Flat(), "EPSG:26914", data_folder=self.data, http_get=given)
        self.assertIs(src.http_get, given)
        self.assertEqual(urls, [])

    def test_download_off_gives_no_source_and_says_so(self):
        from damit_runner.core import crestburn as cb
        src, note = cb.pick_source("", _Flat(), "EPSG:26914", data_folder=self.data, allow_download=False)
        self.assertIsNone(src)
        self.assertTrue(note.startswith("no 1 m terrain: "), note)

    def test_no_data_folder_gives_no_source_and_says_so(self):
        from damit_runner.core import crestburn as cb
        src, note = cb.pick_source("", _Flat(), "EPSG:26914", data_folder="")
        self.assertIsNone(src)
        self.assertEqual(note, "no 1 m terrain: give a crest-burn DEM, use a 1 m DEM for the run, or set the "
                               "suite data folder so USGS 3DEP 1 m can be downloaded")

    def test_the_run_sets_the_burn_up_from_the_data_folder(self):
        from damit_runner.core import crestburn as cb
        from damit_runner.core import workflow as wf
        st = wf.RunSettings()
        self.assertTrue(st.crest_burn and st.crest_burn_download)
        self.assertEqual(st.crest_burn_data_folder, "")
        st.road_lines = ROAD
        # no data folder: every DamIT run until 0.38.2, and still a run with no data folder set. The report and
        # its warning are written at the end of the run (test_with_no_data_folder_the_run_is_as_before)
        rep, logs = {}, []
        burner = wf._crest_burn_setup(st, _Flat(), None, rep, logs.append, None)
        self.assertIsNone(burner.fine)
        self.assertTrue(burner.why.startswith("no 1 m terrain"), burner.why)
        self.assertEqual(rep["crest_burn"]["source"], burner.why)
        # with it the burn is set up on USGS 3DEP 1 m
        st.crest_burn_data_folder = self.data
        rep = {}
        burner = wf._crest_burn_setup(st, _Flat(), None, rep, logs.append, None)
        self.assertIsInstance(burner, cb.CrestBurnTerrain)
        self.assertIsInstance(burner.fine, cb.ThreeDepSource)
        self.assertEqual(burner.fine.data_folder, self.data)
        self.assertEqual(rep["crest_burn"]["source"], cb.SRC_3DEP)


@unittest.skipUnless(HAVE, "numpy needed")
class Offline(unittest.TestCase):
    """The 1 m tiles cannot be downloaded (no network, or USGS answering 502 / 504)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="damit_cb_off_")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.data = os.path.join(self.tmp, "data")
        os.makedirs(self.data)
        self.urls, self.waits = [], []

    def _source(self, cancel=None, log=None):
        from damit_runner.core import crestburn as cb
        src = cb.ThreeDepSource(self.data, "EPSG:26914", _no_network(self.urls), cancel, log)
        src.sleep = self.waits.append
        src._box_5070 = lambda b: b                         # the box as it is: no GDAL needed for the reprojection
        return src

    def _cache_files(self):
        return [f for _b, _d, files in os.walk(self.data) for f in files]

    def test_one_call_tries_four_times_and_waits_100_s(self):
        from damit_runner.compat import terrain_cache as TC
        from damit_runner.core import crestburn as cb
        logs = []
        src = self._source(log=logs.append)
        with self.assertRaises(TC.TerrainError) as cm:
            src.max_grid((0.0, 0.0, 2560.0, 2560.0), 10.0, (256, 256))      # one 256-cell chunk of a 10 m model
        self.assertEqual(cb.RETRY_WAIT_S, (10.0, 30.0, 60.0))
        self.assertEqual(self.waits, [10.0, 30.0, 60.0])
        self.assertIn("4 of 4 terrain tile(s) could not be downloaded", str(cm.exception))
        self.assertIn("getaddrinfo failed", str(cm.exception))
        # four 2 km tiles, four attempts; with GDAL each failed tile is asked for once more, as a quarter
        self.assertIn(len(self.urls), (16, 32))
        self.assertTrue(all(u.startswith("https://elevation.nationalmap.gov/arcgis/rest/services/3DEPElevation/"
                                         "ImageServer/exportImage?") for u in self.urls))
        self.assertEqual(len([m for m in logs if "trying again in" in m]), 3)
        self.assertEqual(self._cache_files(), [])           # no half tile, no VRT left behind
        self.assertEqual((src.fetched, src.cached), (0, 0))

    def test_damit_setup_leaves_out_what_a_read_can_leave_behind(self):
        # the scan's rule and the Runner's file name are in two plugins: the name is taken from a real call
        from damit_runner.compat import terrain_cache as TC
        from damit_setup import core as setup
        asked = []

        def get(box, cell, cdir, fetch, vrt, **_k):
            asked.append(vrt)
            raise TC.TerrainError("stopped")
        with mock.patch.object(TC, "get", get), self.assertRaises(TC.TerrainError):
            self._source(cancel=lambda: True).max_grid((0.0, 0.0, 2560.0, 2560.0), 10.0, (256, 256))
        self.assertEqual(len(asked), 1)
        self.assertTrue(asked[0].endswith(".vrt"), asked)
        open(asked[0], "w").close()
        self.assertEqual(setup.scan(self.data)[0]["terrain"], [])

    def test_a_cancelled_run_does_not_wait(self):
        from damit_runner.compat import terrain_cache as TC
        src = self._source(cancel=lambda: True)
        with self.assertRaises(TC.TerrainError):
            src.max_grid((0.0, 0.0, 2560.0, 2560.0), 10.0, (256, 256))
        self.assertEqual((self.waits, self.urls), ([], []))

    def test_a_read_goes_on_without_the_burn_and_the_next_read_waits_again(self):
        from damit_runner.core import crestburn as cb
        logs = []
        t = cb.CrestBurnTerrain(_Flat(), [[(0.0, 205.0), (1000.0, 205.0)]], self._source(), logs.append)
        g = t.read((0.0, 0.0, 400.0, 400.0), 10.0)
        self.assertEqual((self.waits, self.urls), ([], []))  # not armed: the plain DEM, nothing asked for
        t.arm()
        g = t.read((0.0, 0.0, 400.0, 400.0), 10.0)
        self.assertTrue((g.data == 100.0).all())            # the DEM as it is: nothing raised
        self.assertEqual(self.waits, [10.0, 30.0, 60.0])
        self.assertEqual(len(t.errors), 1)
        self.assertTrue(t.errors[0].startswith("TerrainError: "), t.errors[0])
        st = t.stats[10.0]
        self.assertEqual((st["raised"], st["fine_missing"]), (0, st["needed"]))
        said = "Crest burn: the 1 m ground could not be read: "
        self.assertEqual([m for m in logs if m.startswith(said)], [said + t.errors[0]])
        # the failure is not remembered: the same read asks and waits again (said once in the log)
        g = t.read((0.0, 0.0, 400.0, 400.0), 10.0)
        self.assertTrue((g.data == 100.0).all())
        self.assertEqual(self.waits, [10.0, 30.0, 60.0] * 2)
        self.assertEqual(len(t.errors), 1)
        self.assertEqual(len([m for m in logs if m.startswith(said)]), 1)
        # a read finer than the burn's smallest cell (4 m) asks for nothing
        t.read((0.0, 195.0, 12.0, 216.0), 3.0)
        self.assertEqual(len(self.waits), 6)

    def _run(self, data_folder, study=False, **kw):
        """One dam through workflow.run_dam (or, with `study`, through the sensitivity study): LISFLOOD-FP
        stubbed, a synthetic valley, a road across it."""
        from damit_runner.core import crestburn as cb
        from damit_runner.core import sensitivity as sm
        from damit_runner.core import workflow as wf
        from damit_runner.tests.dwr_helpers import _dam, _settings, fake_models
        from damit_runner.tests.dwr_synthetic import SyntheticTerrain, npy_writer
        opts = dict(max_iterations=1, products=False)
        opts.update(kw)
        st = _settings(**opts)
        st.road_lines = ROAD
        st.crest_burn_data_folder = data_folder
        st.crest_burn_http = _no_network(self.urls)
        models, logs = [], []
        out = os.path.join(self.tmp, "T1")
        with fake_models(calls=models), \
                mock.patch.object(cb, "time", types.SimpleNamespace(sleep=self.waits.append)), \
                mock.patch.object(cb.ThreeDepSource, "_box_5070", lambda self, b: b):
            if study:
                res = sm.run_sensitivity(_dam(), (0.0, 0.0), st, SyntheticTerrain(), npy_writer, out,
                                         log=logs.append, max_cases=2, cell_check=False)
                return res, None, models, logs
            res = wf.run_dam(_dam(), (0.0, 0.0), st, SyntheticTerrain(), npy_writer, out, log=logs.append)
        with open(res.report_json, encoding="utf-8") as fh:
            rep = json.load(fh)
        return res, rep, models, logs

    def test_a_whole_run_finishes_without_the_burn_and_says_so(self):
        from damit_runner.core import crestburn as cb
        res, rep, models, logs = self._run(self.data)
        self.assertTrue(rep.get("run_finished"))
        self.assertEqual(len(models), 1)                    # the flood model ran
        entry = rep["crest_burn"]
        self.assertEqual((entry["on"], entry["applied"], entry["source"]), (True, False, cb.SRC_3DEP))
        self.assertEqual(entry["cells_without_1m_ground"], entry["cells_checked"])
        self.assertEqual((entry["tiles_downloaded"], entry["tiles_cached"]), (0, 0))
        self.assertEqual(len(entry["errors"]), 1)
        self.assertNotIn("raised_cells", entry)
        self.assertTrue(rep["summary"]["crest_burn"].startswith("not applied: TerrainError: "), rep["summary"])
        mine = [w for w in res.warnings if "rest burn" in w]
        self.assertEqual(len(mine), 1, mine)
        self.assertTrue(mine[0].startswith("Crest burn is on but was not applied: TerrainError: "), mine[0])
        self.assertIn("Resume off", mine[0])
        self.assertIn("could not be downloaded", mine[0])
        self.assertIn("Crest burn: 1 road / rail line(s); 1 m crests from " + cb.SRC_3DEP, logs)
        # every read that asks for the 1 m ground waits 10 + 30 + 60 s before it gives up: one read per model
        # pass and one before them, so two reads and 200 s here (the waits are recorded, not slept)
        self.assertEqual(self.waits, [10.0, 30.0, 60.0] * (len(models) + 1))
        self.assertEqual(sum(self.waits), 200.0)
        self.assertEqual(self._cache_files(), [])

    def test_every_model_pass_adds_a_read_and_100_s(self):
        _res, rep, models, _logs = self._run(self.data, max_iterations=2)
        self.assertTrue(rep.get("run_finished"))
        self.assertEqual(len(models), 2)                    # the domain of the synthetic valley grows once
        self.assertEqual(self.waits, [10.0, 30.0, 60.0] * (len(models) + 1))
        self.assertEqual(sum(self.waits), 300.0)

    def test_every_run_of_a_sensitivity_study_waits_again(self):
        # a failed download is not remembered from one run to the next: every run of the study sets its own
        # burn up and waits its 200 s (one-pass runs here; two cases are enough to show it, the study's own
        # list is longer)
        res, _rep, models, _logs = self._run(self.data, study=True)
        self.assertEqual(len(models), 3)                    # the base run and two cases
        self.assertIsNotNone(res.base.final_si)
        self.assertEqual(self.waits, [10.0, 30.0, 60.0] * 2 * len(models))
        self.assertEqual(self._cache_files(), [])

    def test_with_no_data_folder_the_run_is_as_before(self):
        res, rep, models, _logs = self._run("")
        self.assertTrue(rep.get("run_finished"))
        self.assertEqual(len(models), 1)
        self.assertFalse(rep["crest_burn"]["applied"])
        mine = [w for w in res.warnings if "rest burn" in w]
        self.assertEqual(len(mine), 1, mine)
        self.assertTrue(mine[0].startswith("Crest burn is on but was not applied: no 1 m terrain"), mine[0])
        self.assertEqual((self.waits, self.urls), ([], []))  # nothing asked for, no wait


class _Raised:
    """A 1 m source that stands 1 m above the synthetic valley everywhere. With `down` set it fails, as the
    3DEP source does when its tiles cannot be downloaded."""
    label = "a 1 m DEM (test)"

    def __init__(self):
        self.calls = 0
        self.down = False

    def max_grid(self, bounds, cell, shape):
        from damit_runner.tests.dwr_synthetic import valley
        if self.down:
            raise OSError("the 1 m tiles cannot be downloaded (test)")
        self.calls += 1
        ny, nx = shape
        xs = bounds[0] + (np.arange(nx) + 0.5) * cell
        ys = bounds[3] - (np.arange(ny) + 0.5) * cell
        X, Y = np.meshgrid(xs, ys)
        return valley(X, Y) + 1.0


@unittest.skipUnless(HAVE, "numpy needed")
class RunKey(unittest.TestCase):
    """core/workflow.py key_settings leaves the data folder out of a run's key (DamSafety Runner 3.15.0: it
    "only says where the same 1 m ground comes from"). In DamIT the folder was never there, so a checkpoint made
    before 0.38.2 with the burn on holds a flood without the burn, under the key a run with the burn has. So
    does a checkpoint made from 0.38.2 on by a run whose 1 m tiles could not be downloaded."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="damit_cb_key_")
        self.addCleanup(shutil.rmtree, self.tmp, True)

    def test_the_key_does_not_name_the_data_folder(self):
        from damit_runner.core import workflow as wf
        from damit_runner.tests.dwr_helpers import _dam, _settings
        before, after = _settings(), _settings()
        after.crest_burn_data_folder = self.tmp
        self.assertEqual(wf.key_settings(before), wf.key_settings(after))
        self.assertIs(wf.key_settings(after)["crest_burn"], True)
        self.assertNotIn("crest_burn_data_folder", wf.key_settings(after))
        self.assertEqual(wf._hash(*wf.run_key_parts(_dam(), (0.0, 0.0), before, {}, None)),
                         wf._hash(*wf.run_key_parts(_dam(), (0.0, 0.0), after, {}, None)))
        # the burn switched off is another run
        off = _settings(crest_burn=False)
        self.assertNotEqual(wf.key_settings(off), wf.key_settings(before))

    def _run(self, data_folder, resume, fine):
        from damit_runner.core import crestburn as cb
        from damit_runner.core import workflow as wf
        from damit_runner.tests.dwr_helpers import _dam, _settings, fake_models
        from damit_runner.tests.dwr_synthetic import SyntheticTerrain, npy_writer
        real = cb.pick_source

        def pick(explicit, terrain_src, work_srs, data_folder="", *a, **k):
            if data_folder:                                 # after the fix: the data folder gives a 1 m source
                return fine, fine.label
            return real(explicit, terrain_src, work_srs, data_folder, *a, **k)
        st = _settings(max_iterations=1, products=False, resume=resume)
        st.road_lines = ROAD
        st.crest_burn_data_folder = data_folder
        models, logs = [], []
        with fake_models(calls=models), mock.patch.object(cb, "pick_source", pick):
            res = wf.run_dam(_dam(), (0.0, 0.0), st, SyntheticTerrain(), npy_writer,
                             os.path.join(self.tmp, "T1"), log=logs.append)
        with open(res.report_json, encoding="utf-8") as fh:
            return json.load(fh), models, logs

    def _no_burn(self, rep, why):
        """The report says that the flood has no raised roads, once, and how to get them."""
        self.assertIs(rep["crest_burn"]["applied"], False)
        self.assertNotIn("raised_cells", rep["crest_burn"])
        self.assertTrue(rep["summary"]["crest_burn"].startswith("not applied: "), rep["summary"])
        mine = [w for w in rep["warnings"] if "rest burn" in w]
        self.assertEqual(len(mine), 1, mine)
        self.assertTrue(mine[0].startswith("Crest burn is on but was not applied: "), mine[0])
        self.assertIn(why, mine[0])
        self.assertIn("Resume off", mine[0])

    def test_resume_says_that_a_flood_made_without_the_burn_has_none(self):
        from damit_runner.core import workflow as wf
        fine = _Raised()
        # before 0.38.2: the burn on, no data folder, so no 1 m source
        rep, models, _logs = self._run("", True, fine)
        self.assertEqual((len(models), fine.calls), (1, 0))
        self._no_burn(rep, "no 1 m terrain")
        self.assertTrue(wf.run_finished(os.path.join(self.tmp, "T1")))      # what damit_run:batch skips by default
        # the same dam again with the data folder and Resume on: the earlier flood is loaded, no model runs, and
        # the report still says what that flood ran on (0.37.x counted raised cells here)
        for _again in range(2):
            rep, models, logs = self._run(self.tmp, True, fine)
            self.assertEqual(models, [])
            self.assertTrue(any(m.startswith("Resuming from the checkpoint") for m in logs), logs[:30])
            self.assertTrue(any(m.startswith("Results loaded from the checkpoint") for m in logs), logs[:30])
            self._no_burn(rep, "no 1 m terrain")
            self.assertEqual(fine.calls, 0)
        # ... and without Resume (the default) the dam is run again, on the burned ground
        rep, models, _logs = self._run(self.tmp, False, fine)
        self.assertEqual(len(models), 1)
        self.assertGreater(fine.calls, 0)
        self.assertTrue(rep["crest_burn"]["applied"])
        self.assertGreater(rep["crest_burn"]["raised_cells"], 0)
        self.assertFalse(any("was not applied" in w for w in rep["warnings"]))

    def test_resume_after_a_run_that_could_not_read_the_1_m_ground(self):
        # a run whose 1 m tiles could not be downloaded finishes without the burn and leaves a checkpoint under
        # the key a run with the burn has
        fine = _Raised()
        fine.down = True
        rep, models, _logs = self._run(self.tmp, False, fine)
        self.assertEqual(len(models), 1)                    # the flood, on the DEM as it is
        self._no_burn(rep, "cannot be downloaded (test)")
        fine.down = False                                   # the tiles can be downloaded again
        rep, models, logs = self._run(self.tmp, True, fine)
        self.assertEqual(models, [])                        # Resume: no flood model runs
        self.assertTrue(any(m.startswith("Results loaded from the checkpoint") for m in logs), logs[:30])
        self._no_burn(rep, "cannot be downloaded (test)")
        # Resume off: the flood is made again, on the burned ground
        rep, models, _logs = self._run(self.tmp, False, fine)
        self.assertEqual(len(models), 1)
        self.assertGreater(rep["crest_burn"]["raised_cells"], 0)
        self.assertEqual([w for w in rep["warnings"] if "rest burn" in w], [])


if __name__ == "__main__":
    unittest.main()
