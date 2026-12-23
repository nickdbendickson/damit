"""DamIT Runner 0.33.1 (audit 2026-12-19, #288): a domain-growth pass cut short by the wall-clock budget keeps the
finished passes.

growth_loop gives each LISFLOOD-FP pass a clock of min(per-run limit, what is left of the budget). A pass that was
started on the shortened clock and stopped there (lisflood.WallLimit) used to propagate out of the loop and fail
the whole run, discarding every finished pass; the loop's own budget branch and the DamSafety loop keep the last
pass's results. numpy only: one_run is stubbed, no engine, no GDAL.
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))
from damit_runner.flood import lisflood as LF     # noqa: E402
from damit_runner.flood import model as M         # noqa: E402

CELL = 10.0


class FakeDem:
    def __init__(self, nx=20, ny=20):
        self.data = np.full((ny, nx), 100.0)
        self.dx = CELL


def _pass(wet_edge=True):
    """A fake pass: a 2 m strip reaching the east edge (so the loop wants to grow), arrival unknown (settled)."""
    dem = FakeDem()
    depth = np.zeros(dem.data.shape)
    if wet_edge:
        depth[8:12, :] = 2.0
    out = {"depth": depth, "arrival_hr": np.full(dem.data.shape, np.nan)}
    info = {"engine": "stub", "wall_s": 1.0, "wall_limit_s": 100.0, "outflow": {}}
    return dem, out, info


class WallBudget(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="damit_budget_")
        self.calls = []

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def params(self, **kw):
        p = dict(M.DEFAULTS, dem="dem.tif", duration_hr=1.0, max_runs=6, max_wall_s=7200.0, max_total_wall_s=100.0)
        p.update(kw)
        return p

    def stub(self, fail_on):
        """one_run that records its wall limit and raises WallLimit on call number fail_on."""
        def one_run(p, wkt, s, hy, bounds, cell, sim_s, workdir, log, cancel, wall_s):
            self.calls.append({"bounds": bounds, "wall_s": wall_s})
            if len(self.calls) == fail_on:
                raise LF.WallLimit("LISFLOOD-FP hit its wall-clock limit of {:.1f} h".format(wall_s / 3600.0))
            return _pass()
        return one_run

    def loop(self, p, fail_on):
        hy = mock.Mock(duration_s=1800.0)
        with mock.patch.object(M, "one_run", self.stub(fail_on)):
            return M.growth_loop(p, "WKT", {"inflow_xy": (100.0, 100.0)}, hy, (0.0, 0.0, 200.0, 200.0), CELL,
                                 self.tmp, lambda *_: None, None)

    def test_a_pass_cut_by_the_budget_keeps_the_previous_pass(self):
        # budget 100 s < per-run 7200 s: every pass runs on the shortened clock; pass 2 is stopped on it
        g = self.loop(self.params(), fail_on=2)
        self.assertEqual(len(self.calls), 2)
        self.assertLess(self.calls[1]["wall_s"], 7200.0)
        self.assertEqual(g["stop"], "wall-clock budget")
        self.assertEqual(len(g["passes"]), 1)
        self.assertEqual(g["bounds"], (0.0, 0.0, 200.0, 200.0))        # pass 1's domain, not the grown one
        self.assertEqual(g["sim_s"], 3600.0)
        self.assertTrue(np.isfinite(g["dem"].data).all())
        self.assertEqual(float(g["out"]["depth"].max()), 2.0)           # pass 1's results
        self.assertTrue(any("wall-clock budget" in w and "pass 2" in w and "pass 1's" in w for w in g["warnings"]),
                        g["warnings"])

    def test_a_first_pass_on_the_limit_still_fails_the_run(self):
        with self.assertRaises(LF.WallLimit):
            self.loop(self.params(), fail_on=1)

    def test_a_pass_on_its_own_full_limit_still_fails_the_run(self):
        # a large budget: pass 2 gets the full per-run limit, so its WallLimit is the engine's own limit, not the budget's
        with self.assertRaises(LF.WallLimit):
            self.loop(self.params(max_total_wall_s=10 * 7200.0), fail_on=2)
        self.assertEqual(self.calls[1]["wall_s"], 7200.0)


if __name__ == "__main__":
    unittest.main()
