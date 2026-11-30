"""DamIT Runner 0.17.0: the start-up self-check of the vendored Boann copy (compat/boann_check.py)
against BOANN.lock, its status line, the Runner's start-up call, and DamIT Setup's line. No QGIS."""
import ast
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
sys.path.insert(0, os.path.join(ROOT, "scripts"))

from damit_runner.compat import boann_check as bc  # noqa: E402
import boann_sync  # noqa: E402


class BoannSelfcheck(unittest.TestCase):
    def test_the_shipped_copy_is_intact_and_agrees_with_boann_sync(self):
        self.assertEqual(bc.selfcheck(), [])
        self.assertEqual(boann_sync.check_vendored(boann_sync.load_lock()), [])
        self.assertEqual(bc.SKIP_DIRS, boann_sync.SKIP_DIRS)
        self.assertEqual(bc.SKIP_SUFFIX, boann_sync.SKIP_SUFFIX)
        self.assertEqual(bc._files(bc.VENDOR), boann_sync.files(boann_sync.VENDOR))
        v = boann_sync.load_lock()["boann_version"]
        self.assertEqual(bc.status_line(), "Boann engine copy self-check: intact (Boann {})".format(v))

    def test_a_changed_missing_or_extra_file_is_named(self):
        d = tempfile.mkdtemp(prefix="boann_selfcheck_")
        try:
            copy = os.path.join(d, "boann")
            shutil.copytree(bc.VENDOR, copy, ignore=shutil.ignore_patterns("__pycache__", "prebuilt"))
            with open(os.path.join(copy, "hydro", "deckio.py"), "ab") as f:
                f.write(b"\n# edited by hand\n")
            os.remove(os.path.join(copy, "grid", "README.md"))
            with open(os.path.join(copy, "hydro", "extra.py"), "w") as f:
                f.write("x = 1\n")
            with open(os.path.join(copy, "hydro", "kernels.cpython-312.so"), "wb") as f:
                f.write(b"\0")                                   # build output: not checked
            p = bc.selfcheck(copy)
            self.assertIn("changed: boann/hydro/deckio.py", p)
            self.assertIn("missing: boann/grid/README.md", p)
            self.assertIn("unexpected file: boann/hydro/extra.py", p)
            self.assertEqual(len(p), 3, p)
            line = bc.status_line(lambda: p, "8.0.0")
            self.assertIn("3 problems (Boann 8.0.0)", line)
            self.assertIn("Reinstall DamIT Runner", line)
            self.assertEqual(bc.selfcheck(copy, os.path.join(d, "no.lock")), ["BOANN.lock missing"])
            bad = os.path.join(d, "bad.lock")
            with open(bad, "w") as f:
                f.write("{not json")
            self.assertTrue(bc.selfcheck(copy, bad)[0].startswith("BOANN.lock unreadable"))
            self.assertTrue(bc.selfcheck(os.path.join(d, "nowhere"))[0].startswith("the Boann folder is missing"))
        finally:
            shutil.rmtree(d, True)

    def test_status_line_lists_at_most_five_and_never_raises(self):
        many = ["missing: boann/f{}.py".format(i) for i in range(8)]
        line = bc.status_line(lambda: many, "1")
        self.assertIn("8 problems", line)
        self.assertIn("and 3 more", line)
        self.assertNotIn("f5.py", line)

        def boom():
            raise OSError("disk")
        self.assertIn("could not run (disk)", bc.status_line(boom, "1"))
        self.assertEqual(bc.log_selfcheck("test"), [])

    def test_the_runner_checks_at_start_up_before_registering(self):
        with open(os.path.join(ROOT, "damit_runner", "plugin.py"), encoding="utf-8") as f:
            src = f.read()
        tree = ast.parse(src)
        init = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == "initGui")
        body = ast.get_source_segment(src, init)
        self.assertLess(body.index("boann_check.log_selfcheck("), body.index("self.initProcessing()"))
        self.assertIn("except Exception", body)

    def test_setup_shows_the_line(self):
        from damit_setup import core
        self.assertEqual(core.runner_selfcheck_line(), bc.status_line())
        with open(os.path.join(ROOT, "damit_setup", "dialog.py"), encoding="utf-8") as f:
            self.assertIn("core.runner_selfcheck_line()", f.read())


if __name__ == "__main__":
    unittest.main()
