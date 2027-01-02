"""Packaging checks for DamIT Core, Setup, Data, Hazard Lite, PMP and Finder (no QGIS needed)."""
import configparser
import os
import sys
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# folder: (display name, hasProcessingProvider, plugin_dependencies, provider id)
PLUGINS = {"damit_core": ("DamIT Core", "no", None, None),
           "damit_setup": ("DamIT Setup", "no", "DamIT Core,DamIT Catalog", None),
           "damit_data": ("DamIT Data", "yes", "DamIT Core", "damit_data"),
           "damit_hazardlite": ("DamIT Hazard Lite", "yes", "DamIT Core,DamIT Catalog", "damit_lite"),
           "damit_pmp": ("DamIT PMP", "yes", "DamIT Core", "damit_pmp"),
           "damit_finder": ("DamIT Finder", "yes", None, "damit_find")}
FORBIDDEN_LAUNCH = re.compile(r"\b(subprocess|Popen|os\.system|os\.exec\w*|QProcess|startDetached)\b")
# DamIT PMP 0.3.0 / 0.4.0 write rain-on-grid FILES for LISFLOOD-FP and ANUGA (damit_pmp:raingrid) and sets up an ANUGA
# rain-on-grid job (damit_pmp:anugarain), so these files name the solvers in help text and file-format notes. They
# still may not import a solver (SOLVER_IMPORT): in QGIS the plugin only writes input files.
SOLVER_NAMES_OK = {os.path.join("damit_pmp", "rainexport.py"), os.path.join("damit_pmp", "algorithms", "pf_algs.py"),
                   os.path.join("damit_pmp", "anugarain.py"), os.path.join("damit_pmp", "launch.py"),
                   os.path.join("damit_pmp", "algorithms", "anuga_algs.py"), os.path.join("damit_pmp", "provider.py"),
                   # 0.4.0: the LISFLOOD-FP rain-on-grid job (damit_pmp:lisfloodrain), counterpart of anugarain
                   os.path.join("damit_pmp", "lisfloodrain.py"), os.path.join("damit_pmp", "algorithms", "lisflood_algs.py")}
SOLVER_IMPORT = re.compile(r"^\s*(import|from)\s+(anuga|lisflood)\b", re.M | re.I)
# The two documented exceptions in damit_pmp (0.3.0, anugarain), narrow on purpose:
#  1. SHARED_DIR: verbatim copies of damit_runner/core files (gmsh mesher, ANUGA worker helpers, launcher). They run
#     only in the ANUGA Python (or, grid.py / terrain.py / gmsh_mesher.py / wallclock.py, as plain helpers), are pinned
#     byte for byte to the runner by damit_pmp/tests/test_runner_shared_sync.py, and so are not edited here.
#  2. LAUNCH_OK: damit_pmp/launch.py, the only PMP module that starts a process (the optional gmsh mesh build, the
#     optional ANUGA run and, 0.4.0, the optional LISFLOOD-FP run). test_launch_is_opt_in checks who may import it
#     (anuga_algs.py and lisflood_algs.py) and that both run switches are off by default.
#     0.4.0 also adds lisflood.py, units.py, data_conventions.py and terrain3dep.py to SHARED_DIR (same rule).
SHARED_DIR = os.path.join("damit_pmp", "runner_shared")
LAUNCH_OK = {os.path.join("damit_pmp", "launch.py")}
TEMPLATE = os.path.join("damit_pmp", "templates", "run_anuga_rain.py")     # runs only in the ANUGA Python
LEGACY_QT_OK = {os.path.join("damit_core", "lib", "qtcompat.py")}      # the one QGIS < 3.38 field-type fallback


def meta(folder):
    cp = configparser.ConfigParser(interpolation=None)
    cp.read(os.path.join(ROOT, folder, "metadata.txt"), encoding="utf-8")
    return cp["general"]


def py_files(folder):
    for base, dirs, files in os.walk(os.path.join(ROOT, folder)):
        dirs[:] = [d for d in dirs if d not in ("tests", "__pycache__")]
        for f in files:
            if f.endswith(".py"):
                yield os.path.join(base, f)


def code_of(path):
    with open(path, encoding="utf-8") as fh:
        return "\n".join(ln.split("#")[0] for ln in fh.read().splitlines())


def _finder_version():
    with open(os.path.join(ROOT, "damit_finder", "finder.py"), encoding="utf-8") as fh:
        for ln in fh:
            if ln.startswith("VERSION = "):
                return ln.split("=", 1)[1].strip().strip('"')


FINDER_VERSION = _finder_version()
PMP_VERSION = "0.5.15"         # DamIT PMP 0.5.15: runner_shared re-copied (Runner 0.47.0); DamIT PMP 0.5.14: runner_shared re-copied (Runner 0.45.0); DamIT PMP 0.5.13: runner_shared re-copied (Runner 0.43.0); DamIT PMP 0.5.12: runner_shared re-copied (Runner 0.39.0); DamIT PMP 0.5.11: runner_shared re-copied (Runner 0.37.1); DamIT PMP 0.5.10: runner_shared re-copied (Boann precision setting); DamIT PMP 0.5.9: runner_shared re-copied (Boann 15.0.1 device plan, ANUGA LiBan engine); DamIT PMP 0.5.8: runner_shared re-copied (an all-NoData domain edge is a closed wall); DamIT PMP 0.5.7: runner_shared re-copied (FV2 / MWDG2 refused without CUDA); DamIT PMP 0.5.6: runner_shared re-copied (Boann 14.11.3, FV2 and sub-grid FV culvert links); DamIT PMP 0.5.5: runner_shared re-copied (Boann 14.11.0, DG2 culvert links); DamIT PMP 0.5.4: runner_shared re-copied (Boann 14.3.0); DamIT PMP 0.5.3: runner_shared re-copied (Boann 10.9.0, source_cfl/acc_advection retired, culvert links); DamIT PMP 0.5.2: runner_shared re-copied (Boann 10.3.0 text); DamIT PMP 0.5.1: runner_shared re-copied (Boann 8.9.0 names); DamIT PMP 0.4.10: metadata % escaped; 0.4.9: feet DEMs in watershed; 0.4.8: no process-wide GDAL exception switch; 0.4.7: temporal.py zip extract re-synced with DamSafety PMP; 0.4.6 (0.4.5): the Atlas 14 core shared byte-identical with DamSafety PMP (the others: Data 0.2.1, Core 0.3.1)
DATA_VERSION = "0.2.2"          # DamIT Data 0.2.2: HPMS lower-case field names, GeoJSON paging; 0.2.1: an update that cannot replace an open folder says so
HAZARDLITE_VERSION = "0.2.2"     # DamIT Hazard Lite 0.2.2: atomic result writes; 0.2.1: no process-wide gdal.UseExceptions() at import
SETUP_VERSION = "0.3.0"         # DamIT Setup 0.3.0: the Runner's Boann copy self-check line
CORE_VERSION = "0.4.1"          # DamIT Core 0.4.1: address_points_by_state setting; DamIT Core 0.3.3: shipped manning_n 0.05; 0.3.2: from_runner_method records Xu & Zhang runs; 0.3.1: http download_file closes its temp file and the HTTPError on a failed request


class Metadata(unittest.TestCase):
    def test_metadata(self):
        for folder, (name, provider, dep, _) in PLUGINS.items():
            m = meta(folder)
            self.assertEqual(m["name"], name)
            # the Finder engine is shared with DamSafety Finder and versioned with it (its
            # run_info records finder.VERSION); the rest are versioned with the DamIT suite
            self.assertEqual(m["version"], {"damit_finder": FINDER_VERSION, "damit_pmp": PMP_VERSION,
                                             "damit_core": CORE_VERSION,
                                             "damit_data": DATA_VERSION, "damit_hazardlite": HAZARDLITE_VERSION,
                                             "damit_setup": SETUP_VERSION}.get(folder, "0.2.0"))
            self.assertEqual(m["qgisMinimumVersion"], "3.28")
            self.assertEqual(m["qgisMaximumVersion"], "4.99")
            self.assertEqual(m["supportsQt6"], "True")
            self.assertEqual(m["author"], "PierreD")
            self.assertEqual(m["repository"], "https://github.com/nickdbendickson/damit")
            self.assertEqual(m["hasProcessingProvider"], provider, folder)
            self.assertEqual(m.get("plugin_dependencies"), dep, folder)
            for f in ("__init__.py", "plugin.py", "icon.svg", "README.md"):
                self.assertTrue(os.path.exists(os.path.join(ROOT, folder, f)), (folder, f))

    def test_the_finder_ships_its_starter_score_model(self):
        """DamIT Finder names a starter score model in brand.py and the file is in the plugin
        folder (so 'Find fills' scores a first run), and the plugin zip takes it along."""
        import json
        import re
        here = os.path.join(ROOT, "damit_finder")
        with open(os.path.join(here, "brand.py"), encoding="utf-8") as fh:
            m = re.search(r'^DEFAULT_MODEL = "([^"]+)"', fh.read(), re.M)
        self.assertIsNotNone(m, "damit_finder/brand.py names no DEFAULT_MODEL")
        path = os.path.join(here, *m.group(1).split("/"))
        self.assertTrue(os.path.isfile(path), path)
        with open(path, encoding="utf-8") as fh:
            model = json.load(fh)
        self.assertEqual(model["kind"], "finder-fill-score")
        self.assertEqual(model["learner"], "pu-gbm")
        self.assertGreater(model["n_listed"], 100)
        sys.path.insert(0, os.path.join(ROOT, "scripts"))
        try:
            import package_plugins as pp
        finally:
            sys.path.pop(0)
        self.assertTrue(pp._should_include(m.group(1)), "the plugin zip would leave the model out")

    def test_no_damsafety_dependency(self):
        for folder in PLUGINS:
            self.assertNotIn("DamSafety", meta(folder).get("plugin_dependencies", ""), folder)
            for p in py_files(folder):
                self.assertNotRegex(code_of(p), r"\b(DamSafety_\w+|nd_dam_screening|nd_breach_runner)\b", p)

    def test_provider_ids(self):
        ids = {}
        for folder, (_, _, _, pid) in PLUGINS.items():
            if pid:
                with open(os.path.join(ROOT, folder, "provider.py"), encoding="utf-8") as fh:
                    self.assertIn('PROVIDER_ID = "{}"'.format(pid), fh.read())
                ids[pid] = folder
        self.assertFalse(set(ids) & {"damit", "damit_screen", "damit_run", "nddam", "ndbreach"})

    def test_longname_tracks_metadata_version(self):
        """F22: provider longName must read version= from metadata.txt (no hard-coded stale tag)."""
        for folder in ("damit_data", "damit_hazardlite", "damit_pmp", "damit_screener", "damit_runner"):
            with open(os.path.join(ROOT, folder, "provider.py"), encoding="utf-8") as fh:
                src = fh.read()
            self.assertIn("def plugin_version", src, folder)
            self.assertIn("metadata.txt", src, folder)
            self.assertIn("plugin_version()", src, folder)

    def test_qt6_safe_imports(self):
        for folder in PLUGINS:
            for p in py_files(folder):
                src = code_of(p)
                self.assertNotRegex(src, r"\bfrom PyQt[56]\b|\bimport PyQt[56]\b", p)
                if os.path.relpath(p, ROOT) not in LEGACY_QT_OK:
                    self.assertNotIn("QVariant", src, p)

    def test_no_process_launch_and_no_foreign_algorithms(self):
        for folder in PLUGINS:
            for p in py_files(folder):
                code = code_of(p)
                rel = os.path.relpath(p, ROOT)
                if rel.startswith(SHARED_DIR + os.sep):
                    continue                              # the runner's own files, pinned by the sync test
                if rel not in LAUNCH_OK:
                    self.assertIsNone(FORBIDDEN_LAUNCH.search(code), p)
                self.assertNotRegex(code, r"['\"](ndbreach|nddam):\w", p)
                if rel == TEMPLATE:
                    self.assertNotRegex(code.lower(), r"hec-?ras|\bwine\b", p)
                elif rel in SOLVER_NAMES_OK:
                    self.assertIsNone(SOLVER_IMPORT.search(code), p)
                    self.assertNotRegex(code.lower(), r"hec-?ras|\bwine\b", p)
                else:
                    self.assertNotRegex(code.lower(), r"lisflood|anuga|hec-?ras|\bwine\b", p)

    def test_launch_is_opt_in(self):
        """damit_pmp's one launcher: shell-free, imported only by the anugarain and lisfloodrain algorithms, both runs off by default."""
        launch = os.path.join(ROOT, "damit_pmp", "launch.py")
        self.assertNotRegex(code_of(launch), r"shell\s*=\s*True|os\.system")
        for p in py_files("damit_pmp"):
            rel = os.path.relpath(p, ROOT)
            if rel.startswith(SHARED_DIR + os.sep) or rel in LAUNCH_OK:
                continue
            code = code_of(p)
            if re.search(r"import launch\b|from \.launch\b|from \.\.launch\b|runner_shared\.wallclock|import wallclock",
                         code):
                self.assertIn(rel, (os.path.join("damit_pmp", "algorithms", "anuga_algs.py"),
                                    os.path.join("damit_pmp", "algorithms", "lisflood_algs.py")), p)
        with open(os.path.join(ROOT, "damit_pmp", "algorithms", "anuga_algs.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertRegex(src, r'"RUN_ANUGA"[\s\S]{0,200}?defaultValue=False')
        self.assertRegex(src, r'"ANUGA_PYTHON"[\s\S]{0,260}?optional=True')
        self.assertIn("ANUGA Python", src)
        with open(os.path.join(ROOT, "damit_pmp", "algorithms", "lisflood_algs.py"), encoding="utf-8") as fh:
            lsrc = fh.read()
        self.assertRegex(lsrc, r'"RUN_LISFLOOD"[\s\S]{0,200}?defaultValue=False')
        self.assertRegex(lsrc, r'"LISFLOOD_EXE"[\s\S]{0,260}?optional=True')
        self.assertNotIn("subprocess", lsrc)                       # only launch.py starts the process


if __name__ == "__main__":
    unittest.main()
