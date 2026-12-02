"""DamIT hand-off wiring: algorithm ids (defaults and overrides), no ND-suite fallback, the piping default, the DamIT
runner CLI search, and damit:classify. Runs against a fake qgis_process; nothing real is ever started.

    python3 damit_crest/desktop/tests/test_algorithms.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

DESKTOP = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(DESKTOP))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import damit_desktop.qgis_run as qr  # noqa: E402
from damit_desktop.algorithms import (  # noqa: E402
    DEFAULT_ALGORITHMS,
    ENV_VARS,
    HandoffConfigError,
    check_alg_id,
    find_damit_cli,
    load_config,
)
from damit_desktop.handoff import resolved_failure_mode, write_dam_folder  # noqa: E402
from fakeproc import pin_home, write_exe  # noqa: E402

# The parameter lists of the published DamIT algorithms: damit_screener / damit_runner 0.2.0 (rundam launches the
# model with the DamSafety Runner's parameters) and damit_hazard's damit:classify. FAKE_STYLE=nd gives rundam an
# ND-style port's METHOD / TIER enums only.
FAKE_QGIS = r"""#!/usr/bin/env python3
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
Path(os.environ["CALLS"]).open("a").write(" ".join(args) + "\n")
if any(a.startswith(("nddam:", "ndbreach:", "nd_")) for a in args):
    sys.exit(42)
missing = [x for x in os.environ.get("QGIS_MISSING", "").split(",") if x]
SCREEN = ["WORK", "DAMS", "FIELD_MAP", "MODE", "PRESET", "SCENARIOS", "METHODS", "RECEPTORS", "TERRAIN",
          "APPLY_ADVISORIES", "SETTINGS"]
LISTS = {
    "preflight": SCREEN + ["REPORT"],
    "runchain": SCREEN + ["PREFLIGHT", "FAIL_ON_ERROR"],
    "rundam": ["HANDOFF", "DAM_ID", "NID_ID", "IS_NEW", "IS_SAMPLE", "X", "Y", "CRS", "HEIGHT_FT", "STORAGE_ACFT",
               "MODE", "PRESET", "SCENARIOS", "METHODS", "TERRAIN", "HYDROGRAPH", "OUTPUT_FOLDER", "DRY_RUN",
               "DAMS_FOLDER", "DEM", "DEM_Z", "TOP_FT", "AREA_AC", "PMF_FT", "METHOD", "TIER", "CELL", "MANNING",
               "MAX_RUNS", "DURATION_HR", "DURATION_MAX_HR", "LISFLOOD_EXE", "ANUGA_PYTHON", "ENGINE", "DAM_LINES"],
    "download": ["STATE", "EXTENT", "SOURCES", "FOLDER", "FORCE", "MAX_MB"],
    "pointpf": ["POINT", "OUTPUT_CSV", "OUTPUT_JSON"],
    "embankments": ["DEM", "OUT", "EXTENT", "KNOWN"],
}
ENUMS = {"MODE": ["preset", "custom"],
         "ENGINE": ["From Models (TIER)", "LISFLOOD-FP", "ANUGA (LISFLOOD-FP for the extent, then ANUGA)",
                    "HEC-RAS 2D (not run by DamIT Runner)"],
         "METHOD": ["Piping failure, Froehlich (2008) parameters, routed",
                    "Piping failure with a pipe (orifice) phase, Froehlich (2008) size and time",
                    "Overtopping failure, Froehlich (2008) parameters, routed",
                    "Froehlich (1995) piping", "Froehlich (1995) overtopping",
                    "MacDonald & Langridge-Monopolis (1984) earthfill parameters, routed",
                    "Von Thun & Gillette (1990) parameters, routed",
                    "NRCS TR-60 peak breach discharge, triangular hydrograph"],
         "TIER": ["LISFLOOD-FP only", "LISFLOOD-FP for the extent, then ANUGA (final results from ANUGA)",
                  "LISFLOOD-FP then HEC-RAS 2D (final results from HEC-RAS; needs HEC-RAS 6.6, see help)"],
         "PRESET@classify": ["Custom (methods ticked below)", "FEMA P-333 baseline", "Nebraska (unverified)", "North Dakota"],
         "STATE@download": ["(none - use the extent)", "ND - North Dakota", "MN - Minnesota"]}
if args[:1] == ["help"]:
    crash = [x for x in os.environ.get("QGIS_CRASH", "").split(",") if x]
    if args[1] in crash:
        sys.stderr.write("Segmentation fault\n")
        sys.exit(139)
    if args[1] in missing:
        sys.stderr.write("Algorithm %s not found\n" % args[1])
        sys.exit(1)
    name = args[1].split(":", 1)[1]
    if name == "classify":
        # damit_hazard/algorithms/classify.py (PR #1): presets, rasters, the six receptor layers and DOMAIN.
        params = ["PRESET", "METHODS", "MODIFIERS", "SCENARIOS", "OVERRIDES", "APPLY_ADVISORY", "RUN_SCENARIO",
                  "MODEL_DIM", "DEPTH", "VELOCITY", "DV", "WSE", "NONBREACH", "ARRIVAL", "METRES", "TERRAIN", "TERRAIN_UNITS", "STRUCTURES",
                  "ROADS", "RAIL", "FACILITIES", "LIFELINES", "ENVIRONMENT", "DOMAIN", "EXTRA_RUNS", "DAM_JSON",
                  "CHARTS_JSON", "RAIL_TRAINS_LOOKUP", "USA_STRUCTURES", "DAM_NAME", "OUTPUT"]
        if os.environ.get("FAKE_CLASSIFY") == "no-receptors":
            params = [p for p in params if p not in ("STRUCTURES", "ROADS", "RAIL", "FACILITIES", "LIFELINES",
                                                     "ENVIRONMENT", "DOMAIN")]
    elif name == "rundam" and os.environ.get("FAKE_STYLE") == "nd":
        params = ["DAM_ID", "DAMS_FOLDER", "DEM", "METHOD", "TIER", "HEIGHT_FT", "STORAGE_ACFT", "TOP_FT"]
        ENUMS["METHOD"] = ["Overtopping failure, Froehlich (2008) parameters, routed",
                           "Piping failure, Froehlich (2008) parameters, routed"]
        ENUMS["TIER"] = ["LISFLOOD-FP only"]
    else:
        params = LISTS.get(name, ["WORK"])
    for p in params:
        print(p + ": " + p.title())
        opts = ENUMS.get(p + "@" + name) or ENUMS.get(p)
        if opts:
            print("\tArgument type:\tenum")
            print("\tAvailable values:")
            for i, o in enumerate(opts):
                print("\t\t- %d: %s" % (i, o))
    sys.exit(0)
vals = dict(a[2:].split("=", 1) for a in args if a.startswith("--") and "=" in a)
if any(a.endswith(":preflight") for a in args):
    print("READY:\ttrue")
    print("FAILS:\t0")
if any(a.endswith(":runchain") for a in args) and os.environ.get("FAKE_PACKAGE"):
    settings = json.loads(Path(vals["SETTINGS"]).read_text())
    for dam_id in settings.get("dam_ids", []):
        folder = Path(vals["WORK"]) / "handoff" / dam_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "damit_handoff.json").write_text(json.dumps({"schema": "damit.handoff", "screening": {
            "status": "computed_preliminary", "suggested_label": "Significant", "suggested_ordinal": 2,
            "flags": ["preliminary"]}}))
if any(a.endswith(":runchain") for a in args) and os.environ.get("FAKE_CHAIN"):
    # Like DamIT Screener 0.3.5+: FAKE_CHAIN=partial keeps a time-limited flood's maxima (engine2d GAP, "partial:
    # time limit"), writes the package with its preliminary class, then fails the chain (FAIL_ON_ERROR) saying the
    # flood "did not run". FAKE_CHAIN=partial-noclass: the same with no preliminary class in the package.
    # FAKE_CHAIN=fail fails with no package; FAKE_CHAIN=nopkg-timeout writes only steps.json.
    # FAKE_CHAIN=partial-ok / partial-ok-noclass: DamIT Screener 0.3.7+ (damit #146) marks the engine2d step and the
    # package gap partial=true / partial_reason=time_limit and finishes the chain OK (exit 0).
    mode = os.environ["FAKE_CHAIN"]
    new = mode.startswith("partial-ok")
    flags = {"partial": True, "partial_reason": "time_limit"} if new else {}
    if new:
        mode = "partial" if mode == "partial-ok" else "partial-noclass"
    settings = json.loads(Path(vals["SETTINGS"]).read_text())
    Path(os.environ["CALLS"]).open("a").write("SETTINGS " + json.dumps(settings) + "\n")
    dam_id = (settings.get("dam_ids") or [""])[0]
    detail = ("screening flood (built-in, partial: time limit): 5190.8 ac, max 12.49 ft, 3 receptor(s) sampled")
    if mode in ("partial", "partial-noclass", "nopkg-timeout"):
        dam_dir = Path(vals["WORK"]) / "dams" / dam_id
        dam_dir.mkdir(parents=True, exist_ok=True)
        (dam_dir / "steps.json").write_text(json.dumps({"engine2d": {"status": "gap", "detail": detail, "stats": {
            "flooded_acres": 5190.8, "max_depth_ft": 12.49, "sim_time_hr": 18.0, "run_s": 2880.1,
            "timed_out": True, "edge_flag": True}, **flags}}))
    if mode == "partial":
        folder = Path(vals["WORK"]) / "handoff" / dam_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "damit_handoff.json").write_text(json.dumps({"schema": "damit.handoff", "screening": {
            "status": "computed_preliminary", "suggested_label": "Medium", "suggested_ordinal": 2},
            "gaps": [{"step": "engine2d", "status": "gap", "detail": detail, **flags}]}))
    if mode == "partial-noclass":
        # As on Absaraka 2026-11-20: no receptors screened, so the package has no suggestion, only the flood gap.
        folder = Path(vals["WORK"]) / "handoff" / dam_id
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "damit_handoff.json").write_text(json.dumps({"schema": "damit.handoff", "screening": {
            "status": "not_computed", "suggested_label": None, "suggested_ordinal": None},
            "gaps": [{"step": "engine2d", "status": "gap", "detail": detail, **flags},
                     {"step": "suggest", "status": "gap", "detail": "no receptor hydraulics yet"}]}))
    if new:
        print("!!! " + dam_id + ": PARTIAL SCREENING: the screening flood reached its time limit (" + detail + ")")
        print("OK:\ttrue")
        sys.exit(0)
    print("runchain: 1 dam(s) failed: " + dam_id + ": did not run: " + detail)
    sys.exit(1)
if any(a.endswith(":rundam") for a in args) and "OUTPUT_FOLDER" in vals:
    print("RUN_FOLDER:\t" + vals["OUTPUT_FOLDER"] + "/run_1")
    launched = vals.get("DRY_RUN") == "false" and "DAMS_FOLDER" in vals
    print("STATUS:\t" + ("finished" if launched else "prepared"))
    print("MODEL_LAUNCHED:\t" + ("true" if launched else "false"))
    if launched:
        print("ENGINE_USED:\t" + ("builtin" if vals.get("LISFLOOD_EXE") == "builtin" else "LISFLOOD-FP"))
        dam_dir = Path(vals["DAMS_FOLDER"]) / vals["DAM_ID"]
        dam_dir.mkdir(parents=True, exist_ok=True)
        for name in ("Depth (Max).tif", "Velocity (Max).tif", "hmax_ft.tif", "Flood Polygons (Max Depth).geojson"):
            (dam_dir / name).write_bytes(b"fake")
if any(a.endswith(":classify") for a in args):
    # Like damit:classify: it refuses a run without a receptor layer, then writes its report and outputs.
    if not any(k in vals for k in ("STRUCTURES", "ROADS", "RAIL", "FACILITIES", "LIFELINES", "ENVIRONMENT")):
        print("Give at least one receptor layer (structures, roads, rail, facilities, lifelines or environment).")
        sys.exit(1)
    out = Path(vals["OUTPUT"])
    out.mkdir(parents=True, exist_ok=True)
    (out / "fake_env.json").write_text(json.dumps({"GDAL_PAM_ENABLED": os.environ.get("GDAL_PAM_ENABLED")}))
    preset = {"1": "FEMA333", "2": "NE", "3": "ND"}.get(vals.get("PRESET", ""))
    (out / "damit_hazard_report.json").write_text(json.dumps({
        "suggested_class": 2, "suggested_label": "Significant", "generic_label": "Significant",
        "config": {"mode": "preset" if preset else "custom", "preset": preset, "preset_label": preset,
                   "labels": {"2": "Significant", "3": "High"}},
        "driving": [{"method": "M2", "class": 2, "reason": "home wet 2.1 ft", "receptors": ["structure:0"]}],
        "flags": [{"level": "warning", "code": "x", "message": "m", "receptors": []}],
        "per_receptor": {"structure:0": {"rule": 2}, "road:4": {"rule": None, "advisory": 2}},
        "habitability": {"tally": {"wet_structures": 2}},
        # DamIT Hazard 0.7.0: only with footprints to check the structure points against
        **({"needs_review": [{"id": "structure:0", "key": "nsi:7", "type": None, "is_911": True, "depth_ft": 0.0,
                              "footprint_depth_ft": 3.2, "footprint_offset_m": 14.7, "usa_struct_match": "none",
                              "reasons": [{"code": "footprint_offset", "message": "point is 14.7 m from ..."},
                                          {"code": "footprint_offset_class", "message": "changes the class"}]}],
            "needs_review_summary": {"footprint_offset": 1, "footprint_offset_class": 1},
            "footprint_class": "High"} if vals.get("USA_STRUCTURES") else {})}))
    print("CLASS:\tSignificant")
    print("ORDINAL:\t2")
    print("REPORT:\t" + str(out / "damit_hazard_report.md"))
    print("GPKG:\t" + str(out / "damit_hazard_receptors.gpkg"))
    print("OUTPUT:\t" + str(out))
sys.exit(0)
"""

FAKE_CLI = r"""#!/usr/bin/env python3
import os, sys
from pathlib import Path
Path(os.environ["CALLS"]).open("a").write("CLI " + " ".join(sys.argv[1:]) + "\n")
"""

DAM = {
    "nid": "XX00001",
    "name": "Test dam",
    "heightFt": 20,
    "storageAcFt": 300,
    "statedDatum": "NAVD88",
    "method": "froehlich",
    "lon": -100.0,
    "lat": 46.75,
}
ANALYSIS = {"datum": {"crestNavdFt": 1000.0}, "breach": {"series": []}, "screen": {"level": "Low"}}

#: A mapped home: enough for damit:classify's STRUCTURES layer without the desk's payload.
SEEDS = [{"id": "h1", "name": "Home", "kind": "house", "lon": -100.0, "lat": 46.74, "padFt": 1}]
AOI = {"type": "Feature", "properties": {}, "geometry": {"type": "Polygon", "coordinates": [
    [[-100.05, 46.70], [-99.95, 46.70], [-99.95, 46.76], [-100.05, 46.70]]]}}
#: What classify-receptors.ts sends (damit_crest/classify_receptors).
PAYLOAD = {
    "format": "damit_crest/classify_receptors", "version": 1, "crs": "EPSG:4326",
    "layers": {
        "STRUCTURES": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-100.0, 46.74]},
             "properties": {"crest_id": "h1", "name": "Home", "kind": "house", "type": "home", "placed": "mapped",
                            "habitable": None, "pad_ft": 1, "distance_km": 1.2, "source": "crest", "source_ref": None}},
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [-100.01, 46.73]},
             "properties": {"crest_id": "m1", "name": "Mobile", "kind": "mobile", "type": "mobile_home",
                            "placed": "desk valley", "habitable": True, "pad_ft": 0}},
            {"type": "Feature", "geometry": {"type": "Point", "coordinates": [999, 46.73]},
             "properties": {"crest_id": "bad", "name": "Off the globe", "kind": "house"}}]},
        "ROADS": {"type": "FeatureCollection", "features": [
            {"type": "Feature", "geometry": {"type": "LineString", "coordinates": [[-100.02, 46.72], [-100.0, 46.725]]},
             "properties": {"crest_id": "r1", "name": "ND 36", "kind": "road", "type": "road", "road_class": "us_state",
                            "aadt": 1200, "placed": "desk valley"}}]},
        "RAIL": {"type": "FeatureCollection", "features": []},
    },
    "domain": AOI,
    "skipped": [{"id": "x", "name": "Far road", "kind": "road",
                 "reason": "a road crossing needs the downstream direction to be drawn as a line"}],
    "placement": {"mapped": 1, "911 address point": 0, "desk valley": 2},
    "direction": "Downstream direction: test",
}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.calls = self.root / "calls.txt"
        self.qgis = write_exe(self.root / "qgis_process", FAKE_QGIS)
        clean = {k: "" for k in ENV_VARS.values()}
        self.env = mock.patch.dict(
            os.environ,
            {
                **clean,
                "HOME": str(self.home),
                "USERPROFILE": str(self.home),
                "QGIS_PROCESS": str(self.qgis),
                "CALLS": str(self.calls),
                "DAMIT_CLI": "",
                "DAMIT_HANDOFF_CONFIG": "",
                "DAMIT_DATA": "",
                "NDSUITE_DATA": "",
                "DAMIT_DEM": "",
                "QGIS_MISSING": "",
                "FAKE_STYLE": "",
                "FAKE_PACKAGE": "",
                "FAKE_CLASSIFY": "",
                "FAKE_CHAIN": "",
                "DAMIT_SCREENING_TIMEOUT_S": "",
                "APPDATA": "",
                "LISFLOOD_EXE": "",
                "DAMIT_LISFLOOD_EXE": "",
                "DAMIT_RUN_CELL": "",
                "DAMIT_RUN_MAX_RUNS": "",
                "DAMIT_RUN_DURATION_HR": "",
                "DAMIT_RUN_DURATION_MAX_HR": "",
                "DAMIT_RAIL_TRAINS_LOOKUP": "",
                # No online receptor lookups in the headless tests (real_receptors.py); test_desk_fixes fakes them.
                "DAMIT_OFFLINE": "1",
                "DAMIT_PLUGIN_TIMEOUT_S": "",
                # No suite-installed qgis-process-damit.sh from this machine's ~/dam-suite.
                "DAMSUITE_PREFIX": str(self.root / "no-dam-suite"),
            },
        )
        self.env.start()
        qr._ENUM_HELP.clear()
        self.saved_dir = qr.SETTINGS_DIR
        qr.SETTINGS_DIR = self.root / "settings"
        qr.SETTINGS_DIR.mkdir()
        self.lines: list[str] = []

    def tearDown(self):
        qr.SETTINGS_DIR = self.saved_dir
        qr._ENUM_HELP.clear()
        self.env.stop()
        self.tmp.cleanup()

    def log(self, line):
        self.lines.append(str(line))

    def calls_text(self) -> str:
        return self.calls.read_text(encoding="utf-8") if self.calls.is_file() else ""

    def work_with_dem(self) -> Path:
        work = self.root / "work"
        work.mkdir(exist_ok=True)
        (work / "dem.tif").write_bytes(b"not a dem")
        return work


class ConfigTests(Base):
    def test_defaults_are_the_damit_ids(self):
        cfg = load_config(qr.SETTINGS_DIR)
        self.assertEqual(cfg.algorithms, DEFAULT_ALGORITHMS)
        self.assertEqual(
            DEFAULT_ALGORITHMS,
            {
                "classify": "damit:classify",
                "preflight": "damit_screen:preflight",
                "runchain": "damit_screen:runchain",
                "rundam": "damit_run:rundam",
                "batch": "damit_run:batch",
                "data": "damit_data:download",
                "pmp": "damit_pmp:pointpf",
                "finder": "damit_find:embankments",
            },
        )
        self.assertTrue(all(src == "default" for src in cfg.sources.values()))
        self.assertEqual(cfg.problems, [])

    def test_environment_beats_the_file_beats_the_default(self):
        (qr.SETTINGS_DIR / "damit-handoff.json").write_text(
            json.dumps({"algorithms": {"preflight": "damit_screener:preflight", "rundam": "damit_runner:rundam"}}),
            encoding="utf-8",
        )
        with mock.patch.dict(os.environ, {"DAMIT_ALG_RUNDAM": "damitrun:onedam"}):
            cfg = load_config(qr.SETTINGS_DIR)
        self.assertEqual(cfg.alg("preflight"), "damit_screener:preflight")
        self.assertEqual(cfg.alg("rundam"), "damitrun:onedam")
        self.assertEqual(cfg.sources["rundam"], "DAMIT_ALG_RUNDAM")
        self.assertEqual(cfg.alg("runchain"), "damit_screen:runchain")

    def test_config_path_from_the_environment(self):
        path = self.root / "elsewhere.json"
        path.write_text(json.dumps({"algorithms": {"classify": "damit_hazard:classify"}}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"DAMIT_HANDOFF_CONFIG": str(path)}):
            self.assertEqual(load_config(None).alg("classify"), "damit_hazard:classify")

    def test_legacy_nd_ids_are_refused_and_the_damit_default_kept(self):
        with mock.patch.dict(os.environ, {"DAMIT_ALG_PREFLIGHT": "nddam:preflight", "DAMIT_ALG_RUNDAM": "ndbreach:rundam"}):
            cfg = load_config(None)
        self.assertEqual(cfg.alg("preflight"), "damit_screen:preflight")
        self.assertEqual(cfg.alg("rundam"), "damit_run:rundam")
        self.assertEqual(len(cfg.problems), 2)
        self.assertTrue(all("North Dakota suite id" in p for p in cfg.problems))

    def test_batch_is_refused_for_the_one_dam_role(self):
        with self.assertRaises(HandoffConfigError):
            check_alg_id("rundam", "damit_run:batch")
        with self.assertRaises(HandoffConfigError):
            check_alg_id("rundam", "not an id")
        self.assertEqual(check_alg_id("batch", "damit_run:batch"), "damit_run:batch")

    def test_a_broken_file_is_reported_not_fatal(self):
        (qr.SETTINGS_DIR / "damit-handoff.json").write_text("{not json", encoding="utf-8")
        cfg = load_config(qr.SETTINGS_DIR)
        self.assertEqual(cfg.algorithms, DEFAULT_ALGORITHMS)
        self.assertTrue(cfg.problems)


class CliSearchTests(Base):
    def plugin_file(self, plugin: str, name: str) -> Path:
        path = self.home / ".local/share/QGIS/QGIS3/profiles/default/python/plugins" / plugin / "scripts" / name
        path.parent.mkdir(parents=True)
        path.write_text(FAKE_CLI, encoding="utf-8")
        return path

    def test_finds_the_damit_runner_cli_in_a_damit_plugin(self):
        path = self.plugin_file("damit_runner", "damit_cli.py")
        found = find_damit_cli(load_config(None))
        self.assertIsNotNone(found)
        self.assertEqual(Path(found).resolve(), path.resolve())

    def test_ignores_the_nd_runner_cli(self):
        self.plugin_file("DamSafety_Runner", "ndbreach_cli.py")
        self.assertIsNone(find_damit_cli(load_config(None)))
        nd = self.root / "ndbreach_cli.py"
        nd.write_text(FAKE_CLI, encoding="utf-8")
        with mock.patch.dict(os.environ, {"DAMIT_CLI": str(nd)}):
            cfg = load_config(None)
        self.assertIsNone(cfg.cli)
        self.assertTrue(any("North Dakota runner CLI" in p for p in cfg.problems))

    def test_finds_the_cli_in_a_windows_profile(self):
        appdata = self.root / "AppData"
        path = appdata / "QGIS/QGIS3/profiles/default/python/plugins/damit_runner/scripts/damit_cli.py"
        path.parent.mkdir(parents=True)
        path.write_text(FAKE_CLI, encoding="utf-8")
        with mock.patch.dict(os.environ, {"APPDATA": str(appdata)}):
            found = find_damit_cli(load_config(None))
        self.assertIsNotNone(found)
        self.assertEqual(Path(found).resolve(), path.resolve())


class HandoffRunTests(Base):
    def test_screening_uses_the_damit_ids_and_never_an_nd_id(self):
        result = qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        text = self.calls_text()
        self.assertIn("run damit_screen:preflight", text)
        self.assertIn("run damit_screen:runchain", text)
        self.assertNotIn("nddam", text)
        self.assertNotIn("ndbreach", text)

    def test_an_override_is_what_runs(self):
        with mock.patch.dict(os.environ, {"DAMIT_ALG_PREFLIGHT": "damit_screener:preflight", "DAMIT_ALG_RUNCHAIN": "damit_screener:runchain"}):
            result = qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        self.assertIn("run damit_screener:preflight", self.calls_text())
        self.assertIn("run damit_screener:runchain", self.calls_text())
        self.assertIn("preflight: damit_screener:preflight (from DAMIT_ALG_PREFLIGHT)", self.lines)

    def test_a_missing_algorithm_stops_before_anything_runs(self):
        with mock.patch.dict(os.environ, {"QGIS_MISSING": "damit_screen:runchain"}):
            result = qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertEqual(result["missingAlgorithm"], "damit_screen:runchain")
        self.assertNotIn("run ", self.calls_text())
        self.assertTrue(any("not installed" in line and "DAMIT_ALG_RUNCHAIN" in line + " ".join(self.lines) for line in self.lines))
        self.assertTrue(any("ND suite ids are not used as a fallback" in line for line in self.lines))

    def test_a_crashed_qgis_process_is_not_reported_as_not_installed(self):
        with mock.patch.dict(os.environ, {"QGIS_CRASH": "damit_screen:preflight"}):
            result = qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        text = " ".join(self.lines)
        self.assertIn("crashed (exit 139)", text)
        self.assertNotIn("is not installed in this QGIS", text)
        self.assertNotIn("run ", self.calls_text())

    def test_missing_rundam_does_not_fall_back(self):
        work = self.work_with_dem()
        with mock.patch.dict(os.environ, {"QGIS_MISSING": "damit_run:rundam"}):
            result = qr.run_model(DAM, ANALYSIS, str(work), self.log)
        self.assertFalse(result["ok"])
        self.assertNotIn("run ", self.calls_text())
        self.assertNotIn("ndbreach", self.calls_text())

    def test_one_dam_model_runs_rundam_never_batch(self):
        work = self.work_with_dem()
        result = qr.run_model(DAM, ANALYSIS, str(work), self.log)
        self.assertTrue(result["ok"], self.lines)
        text = self.calls_text()
        self.assertIn("run damit_run:rundam", text)
        self.assertNotIn("batch", text)
        self.assertTrue(any("damit_run:batch was not started" in line for line in self.lines))


class PublishedInterfaceTests(Base):
    """The arguments damit_screen:preflight / runchain and damit_run:rundam (0.2.0) declare, and nothing else."""

    def runs(self) -> list[str]:
        return [line for line in self.calls_text().splitlines() if line.startswith("run ")]

    def test_screening_sends_a_dams_layer_mode_preset_and_settings(self):
        dam = {**DAM, "classification": {"mode": "preset", "preset": "NE"}}
        result = qr.run_screening(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        pre, chain = self.runs()
        work = self.root / "work"
        for run in (pre, chain):
            self.assertIn(f"--WORK={work.resolve()}", run)
            self.assertIn("--DAMS=" + str(Path(result["folder"]) / "dam_point.geojson"), run)
            self.assertIn("--MODE=0", run)
            self.assertIn("--PRESET=NE", run)
            self.assertIn("--SETTINGS=", run)
        self.assertIn("--REPORT=", pre)
        self.assertIn("--PREFLIGHT=true", chain)
        self.assertIn("--FAIL_ON_ERROR=true", chain)
        self.assertNotIn("--DAM_ID=", chain)  # damit_screen:runchain filters by the settings' dam_ids
        self.assertNotIn("--LOG=", chain)
        settings = json.loads((work / "damit_settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["dam_ids"], ["XX00001"])
        layer = json.loads((Path(result["folder"]) / "dam_point.geojson").read_text(encoding="utf-8"))
        feature = layer["features"][0]
        self.assertEqual(feature["geometry"]["coordinates"], [-100.0, 46.75])
        self.assertEqual(feature["properties"]["dam_id"], "XX00001")
        self.assertEqual(feature["properties"]["storage_acft"], 300)
        self.assertEqual(feature["properties"]["top_of_dam_elev_ft"], 1000.0)

    def test_custom_mode_sends_scenarios_and_methods(self):
        dam = {**DAM, "classification": {"mode": "custom", "methods": ["S1", "S5", "M1", "M13", "R2"]}}
        qr.run_screening(dam, ANALYSIS, str(self.root / "work"), self.log)
        pre = self.runs()[0]
        self.assertIn("--MODE=1", pre)
        self.assertIn("--SCENARIOS=S1,S5", pre)
        self.assertIn("--METHODS=M1,M13", pre)
        self.assertNotIn("--PRESET=", pre)

    def test_the_hand_off_package_is_read_back(self):
        with mock.patch.dict(os.environ, {"FAKE_PACKAGE": "1"}):
            result = qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        self.assertEqual(result["screening"]["suggested_label"], "Significant")
        self.assertTrue(any("preliminary Significant" in line and "not an official" in line for line in self.lines))

    def test_rundam_uses_the_package_and_launches_the_model(self):
        # 0.2.0, like the original Crest's ndbreach:rundam: DRY_RUN off, the DamSafety Runner's METHOD / TIER /
        # DAMS_FOLDER / DEM, and the model's rasters come back from the dam folder.
        work = self.work_with_dem()
        with mock.patch.dict(os.environ, {"FAKE_PACKAGE": "1"}):
            qr.run_screening(DAM, ANALYSIS, str(work), self.log)
        result = qr.run_model(DAM, ANALYSIS, str(work), self.log)
        self.assertTrue(result["ok"], self.lines)
        run = self.runs()[-1]
        self.assertTrue(run.startswith("run damit_run:rundam "))
        self.assertIn("--HANDOFF=" + str(work.resolve() / "handoff" / "XX00001" / "damit_handoff.json"), run)
        self.assertIn("--DRY_RUN=false", run)
        self.assertIn("--OUTPUT_FOLDER=" + str(work.resolve() / "runs"), run)
        self.assertIn("--DAMS_FOLDER=" + str(work.resolve() / "dams"), run)
        self.assertIn("--DEM=" + str(work.resolve() / "dem.tif"), run)
        self.assertIn("--METHOD=0", run)       # Froehlich (2008) piping, the default
        self.assertIn("--TIER=0", run)         # LISFLOOD-FP only
        self.assertIn("--TOP_FT=1000.0", run)
        self.assertNotIn("--LISFLOOD_EXE=", run)   # empty: an installed LISFLOOD-FP, else the built-in engine
        self.assertNotIn("--ENGINE=", run)
        # DWR-2801: the DamSafety Runner's defaults are sent, not left to whatever the algorithm was given before
        for arg in ("--CELL=10.0", "--MAX_RUNS=6", "--DURATION_HR=0.0", "--DURATION_MAX_HR=96.0"):
            self.assertIn(arg, run)
        self.assertEqual(result["runFolder"], str(work.resolve() / "runs") + "/run_1")
        self.assertTrue(result["modelLaunched"])
        dam_dir = work.resolve() / "dams" / "XX00001"
        self.assertEqual(result["depthRaster"], str(dam_dir / "Depth (Max).tif"))
        self.assertEqual(result["velocityRaster"], str(dam_dir / "Velocity (Max).tif"))
        self.assertEqual(result["hmaxRaster"], str(dam_dir / "hmax_ft.tif"))
        self.assertEqual(result["floodPolygons"], str(dam_dir / "Flood Polygons (Max Depth).geojson"))

    def test_rundam_run_settings_from_the_dam_record_and_environment(self):
        work = self.work_with_dem()
        exe = self.root / "bin" / "lisflood"
        exe.parent.mkdir()
        exe.write_text("#!/bin/sh\nexit 1\n", encoding="utf-8")
        with mock.patch.dict(os.environ, {"LISFLOOD_EXE": str(exe), "DAMIT_RUN_MAX_RUNS": "4",
                                          "DAMIT_RUN_DURATION_MAX_HR": "48"}):
            qr.run_model({**DAM, "lisflood": {"cellSizeM": 20}}, ANALYSIS, str(work), self.log)
        run = self.runs()[-1]
        for arg in ("--CELL=20.0", "--MAX_RUNS=4", "--DURATION_HR=0.0", "--DURATION_MAX_HR=48.0",
                    f"--LISFLOOD_EXE={exe}"):
            self.assertIn(arg, run)
        self.assertTrue(any("CELL from dam record" in line and "MAX_RUNS from DAMIT_RUN_MAX_RUNS" in line
                            for line in self.lines), self.lines)
        # builtin still wins over an environment LISFLOOD_EXE
        with mock.patch.dict(os.environ, {"LISFLOOD_EXE": str(exe)}):
            qr.run_model(DAM, ANALYSIS, str(work), self.log, model="builtin")
        self.assertIn("--LISFLOOD_EXE=builtin", self.runs()[-1])

    def test_runner_settings_defaults_are_damsafety_runner_defaults(self):
        got = qr.runner_settings({}, environ={})
        self.assertEqual({k: got[k] for k in ("CELL", "MAX_RUNS", "DURATION_HR", "DURATION_MAX_HR")},
                         {"CELL": 10.0, "MAX_RUNS": 6, "DURATION_HR": 0.0, "DURATION_MAX_HR": 96.0})
        self.assertIsNone(got["LISFLOOD_EXE"])
        bad = qr.runner_settings({"lisflood": {"cellSizeM": -5, "maxRuns": 0}}, environ={"DAMIT_RUN_CELL": "x"})
        self.assertEqual((bad["CELL"], bad["MAX_RUNS"]), (10.0, 6))

    def test_rundam_builtin_and_anuga_choices(self):
        work = self.work_with_dem()
        qr.run_model(DAM, ANALYSIS, str(work), self.log, model="builtin")
        run = self.runs()[-1]
        self.assertIn("--LISFLOOD_EXE=builtin", run)
        self.assertIn("--TIER=0", run)
        qr.run_model(DAM, ANALYSIS, str(work), self.log, model="anuga")
        self.assertIn("--TIER=1", self.runs()[-1])
        n = len(self.runs())
        result = qr.run_model(DAM, ANALYSIS, str(work), self.log, model="hecras")
        self.assertFalse(result["ok"])
        self.assertEqual(len(self.runs()), n)               # HEC-RAS is never asked for
        self.assertTrue(any("HEC-RAS 2D is not run" in line for line in self.lines))

    def test_rundam_without_a_package_sends_the_dam(self):
        work = self.work_with_dem()
        result = qr.run_model(DAM, ANALYSIS, str(work), self.log)
        self.assertTrue(result["ok"], self.lines)
        run = self.runs()[-1]
        self.assertNotIn("--HANDOFF=", run)
        for arg in ("--DAM_ID=XX00001", "--X=-100.0", "--Y=46.75", "--CRS=EPSG:4326", "--HEIGHT_FT=20.0",
                    "--STORAGE_ACFT=300.0", "--MODE=0", "--DRY_RUN=false", "--TERRAIN="):
            self.assertIn(arg, run)

    def test_rundam_without_a_dem_is_not_started(self):
        result = qr.run_model(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertFalse([r for r in self.runs() if ":rundam" in r])
        self.assertTrue(any("No DEM" in line for line in self.lines))

    def test_screening_sends_the_structures_as_receptors(self):
        dam = {**DAM, "receptors": SEEDS}
        result = qr.run_screening(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        layer = Path(result["folder"]) / "screen_inputs" / "receptors.geojson"
        for run in self.runs():
            self.assertIn("--RECEPTORS=" + str(layer), run)
        feats = json.loads(layer.read_text(encoding="utf-8"))["features"]
        self.assertEqual(len(feats), 1)
        self.assertEqual(feats[0]["properties"]["dam_id"], "XX00001")
        self.assertEqual(feats[0]["properties"]["receptor_type"], "structure")
        self.assertEqual(feats[0]["properties"]["structure_type"], "home")
        self.assertEqual(feats[0]["properties"]["source"], SEEDS[0].get("source") or "crest")   # Hazard's 911 test reads it
        self.assertEqual(feats[0]["geometry"]["coordinates"], [-100.0, 46.74])
        # the desk's payload, when sent with the screen job: its structures (points), not its roads
        qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log, receptors=PAYLOAD)
        feats = json.loads(layer.read_text(encoding="utf-8"))["features"]
        self.assertEqual([f["properties"]["structure_type"] for f in feats], ["home", "mobile_home"])

    def test_screening_without_receptors_sends_none(self):
        qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        for run in self.runs():
            self.assertNotIn("--RECEPTORS=", run)


class PipingDefaultTests(Base):
    def test_resolved_failure_mode(self):
        self.assertEqual(resolved_failure_mode({}), "piping")
        self.assertEqual(resolved_failure_mode({"failureMode": None}), "piping")
        self.assertEqual(resolved_failure_mode({"failureMode": "sideways"}), "piping")
        self.assertEqual(resolved_failure_mode({"failureMode": "Overtopping"}), "overtopping")
        self.assertEqual(qr._method_key({}), ("froehlich", "piping"))

    def test_rundam_gets_the_piping_option_when_none_was_chosen(self):
        # An ND-style runner port with a METHOD enum: the piping option's index is sent.
        work = self.work_with_dem()
        with mock.patch.dict(os.environ, {"FAKE_STYLE": "nd"}):
            qr.run_model(DAM, ANALYSIS, str(work), self.log)
        self.assertIn("--METHOD=1", self.calls_text())  # index 1 = the piping label in the fake help
        self.assertTrue(any(line.startswith("Failure mode: piping (the default") for line in self.lines))

    def test_cli_config_and_dam_json_say_piping(self):
        work = self.work_with_dem()
        cli = self.root / "damit_cli.py"
        cli.write_text(FAKE_CLI, encoding="utf-8")
        dam = {**DAM, "lisflood": {"pointX": 1.0, "pointY": 2.0}}
        with mock.patch.dict(os.environ, {"DAMIT_CLI": str(cli), "DAMIT_PYTHON": sys.executable}):
            result = qr.run_model(dam, ANALYSIS, str(work), self.log)
        self.assertTrue(result["ok"], self.lines)
        self.assertIn("CLI run ", self.calls_text())
        cfg = json.loads((Path(result["folder"]) / "runner_config.json").read_text(encoding="utf-8"))
        self.assertEqual(cfg["breach"], {"method": "piping", "failure_mode": "piping"})
        record = json.loads((Path(result["folder"]) / "dam.json").read_text(encoding="utf-8"))
        self.assertEqual(record["status"][-1]["result"]["failure_mode"], "piping")

    def test_the_dams_layer_says_piping(self):
        result = qr.run_screening(DAM, ANALYSIS, str(self.root / "work"), self.log)
        layer = json.loads((Path(result["folder"]) / "dam_point.geojson").read_text(encoding="utf-8"))
        self.assertEqual(layer["features"][0]["properties"]["failure_mode"], "piping")

    def test_a_chosen_overtopping_is_kept(self):
        work = self.work_with_dem()
        with mock.patch.dict(os.environ, {"FAKE_STYLE": "nd"}):
            qr.run_model({**DAM, "failureMode": "overtopping"}, ANALYSIS, str(work), self.log)
        self.assertIn("--METHOD=0", self.calls_text())


class ClassificationTests(Base):
    def test_dam_json_and_settings_carry_the_choice(self):
        dam = {**DAM, "classification": {"mode": "preset", "preset": "NE", "catalogVersion": "2026-11-09"}}
        with tempfile.TemporaryDirectory() as d:
            folder, _ = write_dam_folder(Path(d), dam, ANALYSIS)
            record = json.loads((folder / "dam.json").read_text(encoding="utf-8"))
        self.assertEqual(record["format"], "damit/dam_record")
        self.assertEqual(record["classification"]["mode"], "preset")
        self.assertEqual(record["classification"]["preset"], "NE")
        self.assertEqual(record["classification"]["tool"], "damit_crest")
        qr.run_screening(dam, ANALYSIS, str(self.root / "work"), self.log)
        settings = json.loads((self.root / "work" / "damit_settings.json").read_text(encoding="utf-8"))
        self.assertEqual(settings["classification"]["preset"], "NE")
        self.assertEqual(settings["format"], "damit/settings")

    def test_custom_mode_keeps_only_method_ids(self):
        dam = {**DAM, "classification": {"mode": "custom", "methods": ["S1", "M2", "R7", "nddam:runchain", "x"]}}
        with tempfile.TemporaryDirectory() as d:
            folder, _ = write_dam_folder(Path(d), dam, ANALYSIS)
            record = json.loads((folder / "dam.json").read_text(encoding="utf-8"))
        self.assertEqual(record["classification"]["methods"], ["S1", "M2", "R7"])
        self.assertNotIn("preset", record["classification"])

    def depth(self) -> str:
        path = self.root / "depth.tif"
        path.write_bytes(b"not a raster")
        return str(path)

    def classify_run(self) -> str:
        return [line for line in self.calls_text().splitlines() if line.startswith("run ")][0]

    def test_classify_sends_the_preset_index_depth_and_flat_record(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(),
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        run = self.classify_run()
        self.assertTrue(run.startswith("run damit:classify "))
        self.assertIn("--PRESET=2", run)  # "Nebraska (unverified)" in the fake help
        self.assertIn("--DEPTH=" + str(Path(dam["depthRaster"]).resolve()), run)
        self.assertIn("--OUTPUT=", run)
        self.assertNotIn("--METHODS=", run)
        self.assertNotIn("--WORK=", run)  # not a damit:classify parameter, so not sent
        record = json.loads((Path(result["folder"]) / "damit_dam.json").read_text(encoding="utf-8"))
        self.assertEqual(record["storage_acft"], 300)
        self.assertIn("--DAM_JSON=" + str(Path(result["folder"]) / "damit_dam.json"), run)
        self.assertEqual(result["suggestedClass"], "Significant")

    def test_classify_sends_a_rail_trains_lookup_only_when_given(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(),
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertNotIn("--RAIL_TRAINS_LOOKUP=", self.classify_run())
        lookup = self.root / "trains.csv"
        lookup.write_text("field,value,trains_per_day,source\nSUBDIV,KO,15,needs PierreD's ruling\n", encoding="utf-8")
        self.calls.write_text("", encoding="utf-8")
        with mock.patch.dict(os.environ, {"DAMIT_RAIL_TRAINS_LOOKUP": str(lookup)}):
            qr.run_classify(dam, ANALYSIS, str(self.root / "work2"), self.log)
        self.assertIn("--RAIL_TRAINS_LOOKUP=" + str(lookup.resolve()), self.classify_run())

    def test_classify_sends_the_chosen_dem_as_terrain(self):
        # Absaraka desk test 2026-11-21: the DEM chosen in the panel never reached damit:classify, so 219 structures
        # on NoData cells next to water were scored dry ("no run DEM / terrain was available").
        dem = self.root / "cass_10m.vrt"
        dem.write_text("<VRTDataset/>", encoding="utf-8")
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(), "demPath": str(dem),
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        self.assertIn("--TERRAIN=" + str(dem.resolve()), self.classify_run())
        self.assertTrue(any(line.startswith("Run DEM / terrain for NoData depth:") for line in self.lines))

    def test_classify_without_a_dem_says_so_and_sends_no_terrain(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(),
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertNotIn("--TERRAIN=", self.classify_run())
        self.assertTrue(any(line.startswith("No DEM chosen:") for line in self.lines))

    def test_screening_flags_are_words_not_dicts(self):
        block = {"suggested_label": None, "status": "not_computed", "flags": [
            {"code": "outside_routed_domain", "message": "Receptor is outside the routed domain", "receptor": "nd911-FE82"},
            "plain flag"]}
        line = qr._package_line("ND00199", block)
        self.assertIn("Receptor is outside the routed domain (nd911-FE82)", line)
        self.assertIn("plain flag", line)
        self.assertNotIn("{", line)
        self.assertNotIn("'code'", line)
        # a flag the chain repeats once per scenario is listed once
        twice = {"suggested_label": None, "flags": [block["flags"][0], dict(block["flags"][0])]}
        self.assertEqual(qr._package_line("ND00199", twice).count("nd911-FE82"), 1)

    def test_qgis_start_up_notices_are_not_logged(self):
        self.assertTrue(qr.is_noise("Can't load library /q/plugins/libpdal_plugin.so: libgflags.so.2.2: cannot open"))
        self.assertTrue(qr.is_noise("gdal.py:330: FutureWarning: Neither gdal.UseExceptions() nor gdal.DontUseExceptions() has been explicitly called."))
        self.assertFalse(qr.is_noise("CLASS: High"))
        self.assertFalse(qr.is_noise("ERROR: the depth raster could not be opened"))

    def test_classify_runs_with_gdal_pam_off(self):
        # GUI chain walk 2026-11-09: classify left <raster>.tif.aux.xml in a read-only run folder. The classify
        # qgis_process gets GDAL_PAM_ENABLED=NO; the desk's own environment is untouched.
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(),
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        before = os.environ.get("GDAL_PAM_ENABLED")
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        env = json.loads((Path(result["folder"]) / "classify" / "fake_env.json").read_text(encoding="utf-8"))
        self.assertEqual(env["GDAL_PAM_ENABLED"], "NO")
        self.assertEqual(os.environ.get("GDAL_PAM_ENABLED"), before)
        self.assertEqual(qr.classify_env()["GDAL_PAM_ENABLED"], "NO")

    def test_classify_record_maps_the_class_of_record_and_writes_is_new(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(), "classOfRecord": "ND MEDIUM (NID hazard Significant)",
               "classification": {"mode": "preset", "preset": "FEMA333", "presetLabel": "FEMA P-333 baseline"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(result["ok"], self.lines)
        record = json.loads((Path(result["folder"]) / "damit_dam.json").read_text(encoding="utf-8"))
        self.assertEqual(record["current_class"], 2)
        self.assertEqual(record["class_of_record_text"], "ND MEDIUM (NID hazard Significant)")
        self.assertIs(record["is_new"], False)

    def test_classify_record_new_dam_and_unmapped_class(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(), "isNew": True, "classOfRecord": "class of record (cleared)",
               "classification": {"mode": "custom", "methods": ["S6", "M1", "R6"]}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        record = json.loads((Path(result["folder"]) / "damit_dam.json").read_text(encoding="utf-8"))
        self.assertIs(record["is_new"], True)
        self.assertNotIn("current_class", record)  # unmapped: omitted, never the raw text
        self.assertTrue(result["ok"], self.lines)

    def test_is_new_is_not_inferred(self):
        from damit_desktop.handoff import write_classify_record
        for extra in ({}, {"classOfRecord": None}, {"isNew": "yes"}, {"isNew": 1}):
            with tempfile.TemporaryDirectory() as d:
                record = json.loads(write_classify_record(Path(d), {**DAM, **extra}).read_text(encoding="utf-8"))
            self.assertIs(record["is_new"], False, extra)
            self.assertNotIn("current_class", record)

    def test_classify_custom_mode_splits_the_ids(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(),
               "classification": {"mode": "custom", "methods": ["S1", "M2", "M8a", "R1"]}}
        qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        run = self.classify_run()
        self.assertIn("--PRESET=0", run)  # Custom
        self.assertIn("--METHODS=M2,M8a", run)
        self.assertIn("--SCENARIOS=S1", run)
        self.assertIn("--MODIFIERS=R1", run)

    def test_classify_without_a_depth_raster_stops(self):
        result = qr.run_classify({**DAM, "receptors": SEEDS, "classification": {"mode": "preset", "preset": "FEMA333"}}, ANALYSIS,
                                 str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertNotIn("run ", self.calls_text())
        self.assertTrue(any("depth raster" in line for line in self.lines))

    def test_classify_uses_the_model_rasters_in_the_dam_folder(self):
        work = self.root / "work"
        dam = {**DAM, "receptors": SEEDS, "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        qr.run_folder(dam, ANALYSIS, str(work), self.log)
        dam_dir = work.resolve() / "dams" / "XX00001"
        for name in ("Depth (Max).tif", "Velocity (Max).tif"):
            (dam_dir / name).write_bytes(b"fake")
        result = qr.run_classify(dam, ANALYSIS, str(work), self.log)
        self.assertTrue(result["ok"], self.lines)
        run = self.classify_run()
        self.assertIn("--DEPTH=" + str(dam_dir / "Depth (Max).tif"), run)
        self.assertIn("--VELOCITY=" + str(dam_dir / "Velocity (Max).tif"), run)

    def test_classify_unknown_preset_stops(self):
        dam = {**DAM, "receptors": SEEDS, "depthRaster": self.depth(), "classification": {"mode": "preset", "preset": "ZZ"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertNotIn("run ", self.calls_text())

    def test_classify_missing_stops(self):
        with mock.patch.dict(os.environ, {"QGIS_MISSING": "damit:classify"}):
            result = qr.run_classify(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertEqual(result["missingAlgorithm"], "damit:classify")
        self.assertNotIn("run ", self.calls_text())


    # ---- downstream receptors: the chosen jurisdiction judges them through damit:classify ----------------------

    def test_classify_sends_receptor_layers_domain_and_the_chosen_preset(self):
        dam = {**DAM, "depthRaster": self.depth(), "velocityRaster": self.depth(),
               "geometry": {"aoi": AOI},
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log, receptors=PAYLOAD)
        self.assertTrue(result["ok"], self.lines)
        run = self.classify_run()
        inputs = Path(result["folder"]) / "classify_inputs"
        self.assertIn("--PRESET=2", run)
        self.assertIn("--STRUCTURES=" + str(inputs / "structures.geojson"), run)
        self.assertIn("--ROADS=" + str(inputs / "roads.geojson"), run)
        self.assertIn("--DOMAIN=" + str(inputs / "domain.geojson"), run)
        self.assertIn("--VELOCITY=", run)
        self.assertIn("--DAM_JSON=", run)
        for absent in ("--RAIL=", "--FACILITIES=", "--LIFELINES=", "--ENVIRONMENT=", "--WORK=", "--ENGINE="):
            self.assertNotIn(absent, run)
        self.assertFalse((inputs / "rail.geojson").exists())
        # Hazard's class for the chosen preset comes back with the report read-back.
        c = result["classification"]
        self.assertEqual((c["suggestedClass"], c["ordinal"], c["ranPreset"]), ("Significant", "2", "NE"))
        self.assertEqual(c["layers"], {"STRUCTURES": 2, "ROADS": 1})
        self.assertTrue(c["gpkg"].endswith("damit_hazard_receptors.gpkg"))
        self.assertEqual(c["driving"][0]["method"], "M2")
        self.assertEqual(c["warnings"], 1)
        # What it found affected among the receptors, for the printed report's table.
        self.assertEqual(c["impacted"], {"STRUCTURES": 1, "ROADS": 1})
        self.assertEqual(c["wetStructures"], 2)
        self.assertNotIn("presetMismatch", c)

    def test_receptor_files_have_hazard_field_names_and_geometries(self):
        from damit_desktop.receptors import write_receptor_layers
        with tempfile.TemporaryDirectory() as d:
            out = write_receptor_layers(Path(d), {"geometry": {"aoi": AOI}}, PAYLOAD)
            st = json.loads(Path(out["layers"]["STRUCTURES"]).read_text(encoding="utf-8"))
            rd = json.loads(Path(out["layers"]["ROADS"]).read_text(encoding="utf-8"))
            dom = json.loads(Path(out["domain"]).read_text(encoding="utf-8"))
            manifest = json.loads(Path(out["manifest"]).read_text(encoding="utf-8"))
        self.assertEqual(sorted(out["layers"]), ["ROADS", "STRUCTURES"])
        self.assertEqual({f["geometry"]["type"] for f in st["features"]}, {"Point"})
        self.assertEqual(rd["features"][0]["geometry"]["type"], "LineString")
        props = st["features"][0]["properties"]
        for name in ("crest_id", "name", "kind", "type", "placed", "habitable", "pad_ft"):
            self.assertIn(name, props)
        self.assertEqual(props["type"], "home")
        self.assertEqual(rd["features"][0]["properties"]["road_class"], "us_state")
        self.assertEqual(rd["features"][0]["properties"]["aadt"], 1200)
        self.assertEqual(dom["features"][0]["geometry"]["type"], "Polygon")
        self.assertEqual(st["crs"]["properties"]["name"], "urn:ogc:def:crs:OGC:1.3:CRS84")
        # The desk's skipped receptor and a bad feature are both listed with a reason.
        reasons = " ".join(s["reason"] for s in manifest["skipped"])
        self.assertIn("downstream direction", reasons)
        self.assertIn("no usable", reasons)

    def test_receptor_fallback_uses_mapped_and_911_points_only(self):
        from damit_desktop.receptors import write_receptor_layers
        dam = {"receptors": [
            {"id": "h", "name": "Mapped house", "kind": "house", "lon": -100.0, "lat": 46.7, "padFt": 2},
            {"id": "b", "name": "Barn", "kind": "barn", "lon": -100.01, "lat": 46.7, "habitable": True},
            {"id": "911x", "name": "911: 1 Main", "kind": "house", "source": "nd911", "sourceRef": "G1"},
            {"id": "v", "name": "Valley home", "kind": "house", "station": 0.5, "lateral": 0},
            {"id": "r", "name": "Road", "kind": "road", "station": 0.3, "lateral": 0}],
            "nd911": {"points": [{"nguid": "G1", "lon": -100.02, "lat": 46.69}]}}
        with tempfile.TemporaryDirectory() as d:
            out = write_receptor_layers(Path(d), dam, None)
            st = json.loads(Path(out["layers"]["STRUCTURES"]).read_text(encoding="utf-8"))
        self.assertEqual(out["source"], "record")
        self.assertEqual([f["properties"]["type"] for f in st["features"]], ["home", "farm_occupied", "home"])
        self.assertEqual(st["features"][2]["properties"]["placed"], "911 address point")
        self.assertEqual(sorted(s["id"] for s in out["skipped"]), ["r", "v"])

    def test_classify_without_receptors_is_not_started(self):
        dam = {**DAM, "depthRaster": self.depth(), "receptors": [{"id": "v", "name": "Valley home", "kind": "house"}],
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertTrue(result["noReceptors"])
        self.assertNotIn("run ", self.calls_text())
        text = "\n".join(self.lines)
        self.assertIn("No downstream receptor could be sent", text)
        self.assertIn("Receptor not sent: Valley home", text)
        empty = {**PAYLOAD, "layers": {}, "skipped": []}
        result = qr.run_classify({**dam, "receptors": []}, ANALYSIS, str(self.root / "work"), self.log, receptors=empty)
        self.assertTrue(result["noReceptors"])
        self.assertNotIn("run ", self.calls_text())

    def test_classify_without_depth_is_not_started_even_with_receptors(self):
        dam = {**DAM, "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log, receptors=PAYLOAD)
        self.assertTrue(result["noDepth"])
        self.assertNotIn("run ", self.calls_text())

    def test_classify_custom_methods_go_with_the_receptors(self):
        dam = {**DAM, "depthRaster": self.depth(), "classification": {"mode": "custom", "methods": ["S1", "M2", "R1"]}}
        result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log, receptors=PAYLOAD)
        run = self.classify_run()
        self.assertIn("--PRESET=0", run)
        self.assertIn("--METHODS=M2", run)
        self.assertIn("--STRUCTURES=", run)
        self.assertEqual(result["classification"]["mode"], "custom")
        self.assertIn("custom methods S1,M2,R1", "\n".join(self.lines))

    def test_classify_that_lists_no_receptor_layer_is_not_started(self):
        dam = {**DAM, "depthRaster": self.depth(), "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        with mock.patch.dict(os.environ, {"FAKE_CLASSIFY": "no-receptors"}):
            qr._ENUM_HELP.clear()
            result = qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log, receptors=PAYLOAD)
        qr._ENUM_HELP.clear()
        self.assertTrue(result["noReceptorParams"])
        self.assertNotIn("run ", self.calls_text())

    def test_extra_rasters_are_sent_when_given(self):
        dam = {**DAM, "depthRaster": self.depth(), "dvRaster": self.depth(), "wseRaster": self.depth(),
               "nonbreachRaster": self.depth(), "arrivalRaster": self.depth(),
               "classification": {"mode": "preset", "preset": "NE", "presetLabel": "Nebraska"}}
        qr.run_classify(dam, ANALYSIS, str(self.root / "work"), self.log, receptors=PAYLOAD)
        run = self.classify_run()
        for p in ("--DV=", "--WSE=", "--NONBREACH=", "--ARRIVAL="):
            self.assertIn(p, run)
        self.assertNotIn("--VELOCITY=", run)


class ClassOrdinalTests(unittest.TestCase):
    """hazard_class.class_ordinal: the class of record as damit:classify's current_class (0 Minimal ... 4 Extremely High)."""

    def test_the_crest_nd_sample_string(self):
        from damit_desktop.hazard_class import class_ordinal
        self.assertEqual(class_ordinal("ND MEDIUM (NID hazard Significant)"), 2)
        self.assertEqual(class_ordinal("NID hazard Significant"), 2)
        self.assertEqual(class_ordinal("ND HIGH (NID hazard High)"), 3)
        self.assertEqual(class_ordinal("ND LOW (NID hazard Low)"), 1)

    def test_plain_labels_longest_phrase_first(self):
        from damit_desktop.hazard_class import class_ordinal
        cases = {
            "Minimal": 0, "Very Low": 0, "very-low": 0, "No Public Hazard": 0, "Low": 1, "low hazard": 1,
            "Significant": 2, "Medium": 2, "Intermediate": 2, "High": 3, "HIGH": 3, "High (flagged)": 3,
            "Extremely High": 4, "extremely_high": 4, "Class A": 1, "class B": 2, "Class C": 3, "classc": 3,
        }
        for text, ordinal in cases.items():
            self.assertEqual(class_ordinal(text), ordinal, text)

    def test_numeric_inputs(self):
        from damit_desktop.hazard_class import class_ordinal
        for value, ordinal in ((0, 0), (2, 2), (4, 4), (3.0, 3), ("1", 1), (" 4 ", 4), ("2.0", 2)):
            self.assertEqual(class_ordinal(value), ordinal, value)
        for value in (5, -1, 2.5, "7", float("nan"), float("inf"), True, False):
            self.assertIsNone(class_ordinal(value), value)

    def test_unmapped_and_empty(self):
        from damit_desktop.hazard_class import class_ordinal
        for value in (None, "", "   ", "Undetermined", "unknown", "Not rated", "class of record (cleared)",
                      "Review", "banana", "Class D", [], {}):
            self.assertIsNone(class_ordinal(value), value)


class DataFolderTests(Base):
    def test_damit_data_only_no_nd_suite_pack_fallback(self):
        from damit_desktop.layers import find_data_folder_with_source, use_data_folder

        nd = self.root / "ndpack"
        nd.mkdir()
        (self.home / ".ndsuite").mkdir(exist_ok=True)
        (self.home / ".ndsuite" / "config.json").write_text(json.dumps({"ndsuite/data_folder": str(nd)}), encoding="utf-8")
        with mock.patch.dict(os.environ, {"NDSUITE_DATA": str(nd), "DAMIT_DATA": ""}):
            self.assertEqual(find_data_folder_with_source(), (None, ""))
            (self.root / "work").mkdir()
            result = use_data_folder(self.root / "work", self.log)
            self.assertFalse(result["ok"])
            damit = self.root / "damitdata"
            damit.mkdir()
            with mock.patch.dict(os.environ, {"DAMIT_DATA": str(damit)}):
                self.assertEqual(find_data_folder_with_source(), (str(damit.resolve()), "DAMIT_DATA"))
            (self.home / ".damit").mkdir(exist_ok=True)
            (self.home / ".damit" / "config.json").write_text(json.dumps({"damit/data_folder": str(damit)}), encoding="utf-8")
            self.assertEqual(find_data_folder_with_source(), (str(damit.resolve()), "~/.damit/config.json"))

    def test_default_work_folder_is_damitdams(self):
        with mock.patch.dict(os.environ, {"DAMIT_WORK": ""}):
            self.assertEqual(qr.work_dir(None), (self.home / "DamITDams").resolve())


class ToolTests(Base):
    def test_data_pmp_and_finder_call_the_damit_ids(self):
        os.environ["QGIS_MODE"] = "pass"
        dam = {**DAM, "nid": "ND00199"}
        data = qr.run_data(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(data["ok"], self.lines)
        text = self.calls_text()
        self.assertIn("run damit_data:download", text)
        self.assertIn("--STATE=1", text)  # ND00199 -> ND, index 1 in the fake list
        self.assertNotIn("nddam", text)

        self.calls.write_text("", encoding="utf-8")
        pmp = qr.run_pmp(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(pmp["ok"], self.lines)
        text = self.calls_text()
        self.assertIn("run damit_pmp:pointpf", text)
        self.assertIn("--POINT=-100.0,46.75 [EPSG:4326]", text)
        self.assertIn("_atlas14.csv", text)

        self.calls.write_text("", encoding="utf-8")
        os.environ["DAMIT_DEM"] = str(self.root / "dem.tif")
        (self.root / "dem.tif").write_bytes(b"not a dem")
        found = qr.run_finder(dam, ANALYSIS, str(self.root / "work"), self.log)
        self.assertTrue(found["ok"], self.lines)
        text = self.calls_text()
        self.assertIn("run damit_find:embankments", text)
        self.assertIn("--DEM=", text)
        self.assertIn("_embankments.gpkg", text)

    def test_a_missing_tool_is_not_started(self):
        os.environ["QGIS_MISSING"] = "damit_pmp:pointpf"
        result = qr.run_pmp(DAM, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertEqual(result["missingAlgorithm"], "damit_pmp:pointpf")
        self.assertTrue(any("not started" in line for line in self.lines))

    def test_pmp_without_a_point_stops(self):
        result = qr.run_pmp({"nid": "ND00199"}, ANALYSIS, str(self.root / "work"), self.log)
        self.assertFalse(result["ok"])
        self.assertTrue(any("No dam point" in line for line in self.lines))
        self.assertNotIn("pointpf", self.calls_text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
