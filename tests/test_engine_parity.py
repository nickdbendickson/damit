"""The DamIT <-> DamSafety engine parity gate (scripts/check_engine_parity.py). Pure Python.

The record itself is checked against a DamSafety checkout in CI (.github/workflows/engine_parity.yml) and
here when DAMIT_DWR_CHECKOUT names one."""
import importlib.util
import json
import os
import shutil
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_spec = importlib.util.spec_from_file_location("check_engine_parity",
                                               os.path.join(ROOT, "scripts", "check_engine_parity.py"))
EP = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(EP)


def _tree(root, files):
    for rel, text in files.items():
        p = os.path.join(root, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)


class DiffSha(unittest.TestCase):
    def test_identical_is_empty(self):
        self.assertEqual(EP.diff_sha("a\nb\n", "a\nb\n"), "")

    def test_same_change_on_both_sides_keeps_the_sha(self):
        theirs, mine = "x = 1\nname = 'ND'\ny = 2\n", "x = 1\nname = 'DamIT'\ny = 2\n"
        before = EP.diff_sha(theirs, mine)
        self.assertTrue(before)
        # a fix made on both sides, above and below the branded line (line numbers move)
        fix = lambda s: "import os\n" + s.replace("y = 2", "y = 3")      # noqa: E731
        self.assertEqual(EP.diff_sha(fix(theirs), fix(mine)), before)

    def test_a_change_on_one_side_moves_the_sha(self):
        theirs, mine = "x = 1\nname = 'ND'\n", "x = 1\nname = 'DamIT'\n"
        self.assertNotEqual(EP.diff_sha(theirs + "limit = 24\n", mine), EP.diff_sha(theirs, mine))


class Gate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="damit_parity_")
        self.dwr, self.me = os.path.join(self.tmp, "dwr"), os.path.join(self.tmp, "damit")
        _tree(self.dwr, {"DamSafety_Runner/core/breach.py": "A = 1\nTOOL = 'ND'\n",
                         "DamSafety_Runner/core/grid.py": "G = 1\n",
                         "DamSafety_Runner/core/nd_data.py": "ND = 1\n",
                         "DamSafety_Runner/algorithms.py": "ALG = 1\n",
                         "DamSafety_Core/damsuite/nodata_sample.py": "N = 1\n",
                         "DamSafety_Finder/core/score.py": "S = 1\n"})
        _tree(self.me, {"damit_runner/core/breach.py": "A = 1\nTOOL = 'DamIT'\n",
                        "damit_runner/core/grid.py": "G = 1\n",
                        "damit_runner/core/rundam.py": "OWN = 1\n",          # DamIT's own: not a pair
                        "damit_runner/flood/breach.py": "A = 1\nTOOL = 'ND'\n",
                        "damit_runner/algorithms/engine.py": "ALG = 1\n",
                        "damit_runner/compat/nodata_sample.py": "N = 1\n",
                        "damit_finder/core/score.py": "S = 1\n"})
        self.rec_path = os.path.join(self.me, "damit_runner", "PARITY.json")
        self.rec = EP.update(self.dwr, self.me, self.rec_path)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _check(self):
        return EP.check(self.dwr, EP.load_record(self.rec_path), self.me)

    def test_recorded_state_passes(self):
        problems, counts = self._check()
        self.assertEqual(problems, [])
        self.assertEqual(counts, {"identical": 5, "accepted": 1, "drift": 0})
        self.assertNotIn("damit_runner/core/rundam.py", self.rec["pairs"])
        self.assertEqual(self.rec["not_ported"], ["DamSafety_Runner/core/nd_data.py"])

    def test_damsafety_fix_not_ported_is_drift(self):
        _tree(self.dwr, {"DamSafety_Runner/core/breach.py": "A = 2\nTOOL = 'ND'\n"})
        problems, counts = self._check()
        self.assertEqual(counts["drift"], 2)                     # core/breach.py and flood/breach.py
        self.assertTrue(any(p.startswith("damit_runner/core/breach.py") and "port it" in p for p in problems))

    def test_fix_ported_to_both_passes_again(self):
        _tree(self.dwr, {"DamSafety_Runner/core/breach.py": "A = 2\nTOOL = 'ND'\n"})
        _tree(self.me, {"damit_runner/core/breach.py": "A = 2\nTOOL = 'DamIT'\n",
                        "damit_runner/flood/breach.py": "A = 2\nTOOL = 'ND'\n"})
        self.assertEqual(self._check()[0], [])

    def test_damit_edit_of_an_identical_file_is_drift(self):
        _tree(self.me, {"damit_runner/core/grid.py": "G = 9\n"})
        problems, _ = self._check()
        self.assertEqual(len(problems), 1)
        self.assertIn("damit_runner/core/grid.py", problems[0])

    def test_new_damsafety_module_is_drift_until_listed(self):
        _tree(self.dwr, {"DamSafety_Runner/core/model_terrain.py": "M = 1\n"})
        problems, _ = self._check()
        self.assertEqual(len(problems), 1)
        self.assertIn("DamSafety_Runner/core/model_terrain.py", problems[0])

    def test_new_ported_file_must_be_recorded(self):
        _tree(self.dwr, {"DamSafety_Runner/core/model_terrain.py": "M = 1\n"})
        _tree(self.me, {"damit_runner/core/model_terrain.py": "M = 1\n"})
        problems, _ = self._check()
        self.assertEqual(len(problems), 1)
        self.assertIn("not in PARITY.json", problems[0])

    def test_a_note_is_kept_while_its_difference_is_unchanged(self):
        _tree(self.me, {"damit_runner/core/grid.py": "G = 1\nPORTED = 1\n"})
        rec = EP.update(self.dwr, self.me, self.rec_path, notes={"damit_runner/core/grid.py": "ported from abc"})
        self.assertEqual(rec["pairs"]["damit_runner/core/grid.py"]["note"], "ported from abc")
        self.assertEqual(self._check()[0], [])                   # a note never changes what the gate compares
        rec = EP.update(self.dwr, self.me, self.rec_path)
        self.assertEqual(rec["pairs"]["damit_runner/core/grid.py"]["note"], "ported from abc")
        _tree(self.me, {"damit_runner/core/grid.py": "G = 1\nPORTED = 2\n"})
        rec = EP.update(self.dwr, self.me, self.rec_path)        # a different difference: the old note is dropped
        self.assertNotIn("note", rec["pairs"]["damit_runner/core/grid.py"])
        with self.assertRaises(ValueError):
            EP.update(self.dwr, self.me, self.rec_path, notes={"damit_runner/core/rundam.py": "x"})

    def test_a_tracked_file_outside_the_engine_folders_drifts_when_edited(self):
        _tree(self.dwr, {"DamSafety_Hazard/evalcache.py": "A = 1\n"})
        _tree(self.me, {"damit_hazard/evalcache.py": "A = 1\nNOTE = 'DamIT'\n"})
        EP.update(self.dwr, self.me, self.rec_path, notes={"damit_hazard/evalcache.py": "DamIT wiring"})
        self.assertEqual(self._check()[0], [])
        _tree(self.me, {"damit_hazard/evalcache.py": "A = 2\nNOTE = 'DamIT'\n"})
        problems, counts = self._check()
        self.assertEqual(counts["drift"], 1)
        self.assertTrue(problems[0].startswith("damit_hazard/evalcache.py"))

    def test_update_keeps_forks_and_a_fork_that_is_also_a_pair_drifts(self):
        rec = EP.load_record(self.rec_path)
        rec["forks"] = [{"from": "DamSafety_Core/ui/suite_settings_window.py",
                         "path": "damit_core/ui/suite_settings_window.py",
                         "reason": "rewritten for DamIT settings"}]
        _tree(self.me, {"damit_core/ui/suite_settings_window.py": "# fork\n"})
        with open(self.rec_path, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        again = EP.update(self.dwr, self.me, self.rec_path)
        self.assertEqual(again["forks"], rec["forks"])
        self.assertEqual(self._check()[0], [])
        rec = EP.load_record(self.rec_path)
        rec["forks"] = [{"from": "DamSafety_Runner/core/grid.py", "path": "damit_runner/core/grid.py",
                         "reason": "also a pair"}]
        with open(self.rec_path, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        problems, _ = self._check()
        self.assertTrue(any("also recorded as a pair" in p for p in problems))
        rec["forks"] = [{"from": "DamSafety_Core/ui/x.py", "path": "damit_core/ui/x.py", "reason": "  "}]
        with open(self.rec_path, "w", encoding="utf-8") as fh:
            json.dump(rec, fh)
        problems, _ = self._check()
        self.assertTrue(any("needs path, from and a reason" in p for p in problems))


class Record(unittest.TestCase):
    """The committed PARITY.json."""

    def setUp(self):
        self.rec = EP.load_record()

    def test_shape(self):
        self.assertEqual(self.rec["schema"], "damit.engine_parity")
        self.assertRegex(self.rec["synced_to"], r"^[0-9a-f]{40}$")
        self.assertGreater(len(self.rec["pairs"]), 80)

    def test_every_recorded_file_exists(self):
        for mine in self.rec["pairs"]:
            self.assertTrue(os.path.isfile(os.path.join(ROOT, mine)), mine)

    def test_the_hydraulic_core_is_covered(self):
        for f in ("breach.py", "lisflood.py", "flood.py", "refine.py", "workflow.py",
                  "builtin_lisflood.py", "anuga_model.py"):
            self.assertIn("damit_runner/core/" + f, self.rec["pairs"])
        self.assertIn("damit_runner/flood/breach.py", self.rec["pairs"])
        # hydrology.py (and other algorithms_*-only modules) live under not_ported until wired
        self.assertIn("DamSafety_Runner/core/hydrology.py", self.rec["not_ported"])

    def test_no_ported_file_is_missing_from_the_record(self):
        # a .py under a mapped folder whose DamSafety original was recorded stays recorded; DamIT's own files
        # (no original) are not pairs, so only the count against a real checkout can prove the rest
        dwr = os.environ.get("DAMIT_DWR_CHECKOUT")
        if not dwr:
            self.skipTest("DAMIT_DWR_CHECKOUT not set")
        problems, _ = EP.check(dwr, self.rec)
        self.assertEqual(problems, [])

    def test_ports_outside_runner_and_finder(self):
        tracked = (
            "damit_hazard/evalcache.py",
            "damit_hazard/sampling/fastsample.py",
            "damit_hazard/ui/tokens.py",
            "damit_hazard/ui/ui_fit.py",
            "damit_hazard/ui/ui_widgets.py",
            "damit_screener/core/pack_terrain.py",
            "damit_screener/core/runlock.py",
            "damit_core/lib/display_units.py",
            "damit_core/lib/shared_defaults.py",
            "damit_core/lib/unit_widgets.py",
            "damit_core/tests/qgis_unit_dialog_check.py",
            "damit_core/tests/qgis_unit_windows_check.py",
            "damit_core/tests/test_display_units.py",
        )
        for path in tracked:
            self.assertIn(path, self.rec["pairs"], path)
            self.assertTrue((self.rec["pairs"][path].get("note") or "").strip(), path)
            self.assertTrue(os.path.isfile(os.path.join(ROOT, path)), path)
        forks = self.rec["forks"]
        self.assertIsInstance(forks, list)
        paths = [f["path"] for f in forks]
        self.assertEqual(paths, sorted(paths))
        for fork in forks:
            self.assertTrue(fork.get("from") and fork["reason"].strip(), fork)
            self.assertNotIn(fork["path"], self.rec["pairs"])
            self.assertTrue(os.path.isfile(os.path.join(ROOT, fork["path"])), fork["path"])
        self.assertEqual(paths, [
            "damit_core/ui/suite_settings_window.py",
            "damit_pmp/green_ampt.py",
            "damit_runner/algorithms/dem.py",
        ])

    def test_json_is_stable(self):
        with open(EP.RECORD, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text, json.dumps(self.rec, indent=1, sort_keys=True) + "\n")


if __name__ == "__main__":
    unittest.main()
