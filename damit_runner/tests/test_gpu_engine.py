"""The GPU flood engine (core/metalflood) as a separate engine choice in DamIT, through the live
flood launcher that damit_run:rundam and DamIT Screener use (flood/lisflood.py) and the screener's
engine list. The deck is the LISFLOOD-FP ACC deck the launcher writes; the CPU build of the same
kernels runs it here (no Metal GPU off a Mac)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))

try:
    import numpy as np                                      # noqa: F401
    HAVE = True
except ImportError:                                         # pragma: no cover
    HAVE = False


@unittest.skipUnless(HAVE, "numpy needed")
class GpuEngineChoice(unittest.TestCase):
    def test_find_exe_and_is_gpu_recognise_the_word(self):
        from damit_runner.flood import lisflood as LF
        self.assertTrue(LF.is_gpu("gpu"))
        self.assertTrue(LF.is_gpu("metal"))
        self.assertFalse(LF.is_gpu("builtin"))
        self.assertEqual(LF.find_exe("gpu")["exe"], LF.GPU)
        self.assertEqual(LF.resolve_exe("metal"), LF.GPU)

    def test_screen_choose_engine_offers_gpu(self):
        from damit_runner.flood import screen as SC
        self.assertIn("gpu", SC.ENGINES)
        kind, exe, how, warn = SC.choose_engine("gpu")
        self.assertEqual(kind, "gpu")
        self.assertEqual(exe, "gpu")
        self.assertIsNone(warn)

    def test_screener_engine2d_lists_gpu(self):
        from damit_screener.core import steps as ST
        self.assertIn("gpu", ST.ENGINES)

    def test_live_launcher_runs_the_acc_deck_on_the_gpu_engine(self):
        from damit_runner.flood import lisflood as LF
        from damit_runner.core import metalflood as MF
        from damit_runner.core.metalflood import cases
        if not (MF.metal_available()[0] or MF.find_compiler()):   # metal_available() is (ok, why)
            self.skipTest("no Metal GPU and no C++ compiler for the CPU build")
        os.environ["DAMIT_MF_BACKEND"] = "cpu"              # the CPU build of the same kernels
        try:
            with tempfile.TemporaryDirectory() as d:
                par = cases.valley_deck(d, ny=40, nx=60, dx=20.0, sim_s=1800.0)
                log = []
                info = LF.run(d, par, "gpu", max_wall_s=600.0, log=log.append)
                self.assertIn("BOANN ACC", info["engine"].upper())   # Boann 9+: the clean-room ACC's name
                with open(os.path.join(d, "lisflood.log"), encoding="utf-8") as fh:
                    logtxt = fh.read()
                self.assertIn("Boann ACC", logtxt)
                # the ACC run wrote its maxima: the valley got wet
                mx = os.path.join(d, "results", "run.max")
                self.assertTrue(os.path.isfile(mx))
                a = cases.read_asc(mx)
                self.assertGreater(np.nansum(a > 0.001), 0)
        finally:
            os.environ.pop("DAMIT_MF_BACKEND", None)

    def test_live_launcher_follows_the_precision_variable_and_names_it(self):
        # DamIT Runner 0.37.0: damit_run:rundam and the Screener take DAMSAFETY_MF_PRECISION, say what the
        # run used, and turn a word Boann does not know into the launcher's own error
        from unittest import mock
        from damit_runner.flood import lisflood as LF
        from damit_runner.core import metalflood as MF
        from damit_runner.core.metalflood import cases
        if not (MF.prebuilt_available() or MF.find_compiler()):
            self.skipTest("no C++ compiler for the CPU build")
        with mock.patch.dict(os.environ), tempfile.TemporaryDirectory() as d:
            for k in ("DAMSAFETY_MF_BACKEND", "DAMSAFETY_MF_PRECISION"):
                os.environ.pop(k, None)
            os.environ["DAMIT_MF_BACKEND"] = "cpu"
            for word, want in ((None, "float64"), ("single", "float32"), ("double", "float64")):
                if word:
                    os.environ["DAMSAFETY_MF_PRECISION"] = word
                wd = os.path.join(d, str(word))
                par = cases.valley_deck(wd, ny=20, nx=30, dx=20.0, sim_s=120.0)
                info = LF.run(wd, par, "gpu", max_wall_s=600.0)
                self.assertTrue(info["device"].startswith("CPU"), info)
                self.assertTrue(info["device"].endswith(", " + want), (word, info))
                with open(os.path.join(wd, "lisflood.log"), encoding="utf-8") as fh:
                    self.assertIn("Boann ran on " + info["device"], fh.read())
            for backend, word, part in (("cpu", "quad", "quad"), ("cpu32", "double", "cpu32"),
                                        ("metal", "double", "no double precision")):
                os.environ["DAMIT_MF_BACKEND"], os.environ["DAMSAFETY_MF_PRECISION"] = backend, word
                with self.assertRaises(LF.ModelError) as cm:
                    LF.run(wd, par, "gpu", max_wall_s=600.0)
                self.assertIn(part, str(cm.exception))

    def test_autocrest_is_not_a_run_tool_option(self):
        # Boann 17.1.0: autocrest is off unless a hand-written deck names it. DamIT Runner and
        # Screener do not write the word (same as DWR_Plugins Runner / Screening). Read as text:
        # algorithms/engine.py imports qgis.
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        eng = os.path.join(root, "algorithms", "engine.py")
        with open(eng, encoding="utf-8") as fh:
            src = fh.read()
        i = src.index("FLOOD_ENGINES = ")
        self.assertIn('"lisflood"', src[i:i + 80])
        self.assertTrue(src[i:i + 40].startswith('FLOOD_ENGINES = ("lisflood"'))
        for rel in ("algorithms/engine.py", "core/lisflood.py", "flood/lisflood.py",
                    "wizard_logic.py",
                    os.path.join("..", "damit_screener", "core", "steps.py")):
            path = os.path.normpath(os.path.join(root, rel))
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
            self.assertNotIn("autocrest", text, rel)
            self.assertNotIn("AUTOCREST", text, rel)


# The vendored copy's provenance (BOANN.lock) is tests/test_boann_lock.py (DamIT Runner 0.11.0).


if __name__ == "__main__":
    unittest.main()
