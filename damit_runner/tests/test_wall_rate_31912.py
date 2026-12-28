"""3.191.2: the saved calibrate() rate is at 10 m, and a finished run is seen at once."""
import os
import shutil
import tempfile
import time
import unittest
from unittest import mock

from damit_runner.core import lisflood as lf


def _tmp():
    return tempfile.mkdtemp(prefix="damit_wall_")


def _fake_child(folder, body):
    path = os.path.join(folder, "lisflood")
    with open(path, "w") as fh:
        fh.write("#!/bin/sh\n" + body)
    os.chmod(path, 0o755)
    return path


class WallRate31912(unittest.TestCase):
    def test_the_saved_rate_does_not_depend_on_the_test_flood_cell_size(self):
        d = _tmp()
        try:
            exe = _fake_child(d, "exit 0\n")
            clock = [0.0]

            def run(workdir, par, st, *a, **k):
                clock[0] += {10.0: 2.0, 20.0: 0.5}[lf._par_grid_size(par)[1]]

            with mock.patch.object(lf, "run", run), mock.patch.dict(lf.RATES, clear=True), \
                    mock.patch("time.time", lambda: clock[0]):
                at10 = lf.calibrate(exe, os.path.join(d, "a"))
                self.assertAlmostEqual(lf.known_rate(exe), at10)
                at20 = lf.calibrate(exe, os.path.join(d, "b"), cell_m=20.0, sim_s=900.0)
                self.assertAlmostEqual(at20, 2.0 * at10)
                self.assertAlmostEqual(lf.known_rate(exe), at10)
        finally:
            shutil.rmtree(d)

    def test_a_run_that_ends_is_seen_at_once(self):
        d = _tmp()
        try:
            exe = _fake_child(d, "exit 0\n")
            os.makedirs(os.path.join(d, "results"), exist_ok=True)
            par = os.path.join(d, "run.par")
            with open(par, "w") as fh:
                fh.write("DEMfile unused.dem\n")
            st = lf.LisfloodSettings(exe)
            waits, polls, real = [], [], lf.subprocess.Popen

            class Child(object):
                returncode = None

                def poll(self):
                    polls.append(1)
                    self_outer.assertLess(len(polls), 4, "the run is not waited for")
                    return self.returncode

                def wait(self, timeout=None):
                    waits.append(timeout)
                    if len(waits) < 2:
                        raise lf.subprocess.TimeoutExpired("lisflood", timeout)
                    self.returncode = 3
                    return 3

                def kill(self):
                    raise AssertionError("killed")

            self_outer = self
            lf.subprocess.Popen = lambda *a, **k: Child()
            t0 = time.time()
            try:
                lf._run(d, par, st)
                self.fail("expected ModelError")
            except lf.ModelError as e:
                self.assertIn("stopped with code 3", str(e))
            finally:
                lf.subprocess.Popen = real
            self.assertEqual(waits, [1.0, 1.0])
            self.assertLess(time.time() - t0, 0.9)
        finally:
            shutil.rmtree(d)
