"""The dam's shore of 'Find ponds and dugouts' (core/ponds.py). From DamSafety Screening tests/test_ponds_narrow.py:
DamSafety's Finder has the same rule and no test of its own. Its cases are kept apart from test_core.py, which is a
copy of DamSafety's (scripts/check_engine_parity.py)."""
import unittest

import numpy as np

from ..core import ponds as pd
from . import _pond_shapes as sh


class PondShore(unittest.TestCase):
    """Finder 0.8.1 and 0.9.0."""

    def setUp(self):
        self.dem, self.water, _o = sh.valley_dam(h=2.5, aspect=5, side=0.35, az=0.0)

    def test_a_nodata_pixel_on_the_foot_does_not_split_the_shore(self):
        E = pd.T_EMBANKMENT
        dem, water, _o = sh.valley_dam(h=2.5, aspect=5, side=0.35, az=0.0)
        r = pd.analyze_pond(dem, water, 2.0)
        assert r.pond_type == E and not r.no_flood, r.notes
        p = pd.PondParams()
        centre = (float(np.nonzero(water)[0].mean()), float(np.nonzero(water)[1].mean()))
        runs = pd._shore_runs(dem, water, None, 2.0, r.pool_m, pd._profile(dem, water, None, 2.0, centre, p), p)
        assert len(runs) == 1 and runs[0]["len_m"] >= max(p.min_run_m, 6.0), [x["len_m"] for x in runs]
        for hole in ((48, 45), (48, 46)):                               # on the foot link between two shore hits
            d = dem.copy()
            d[hole] = np.nan
            r = pd.analyze_pond(d, water, 2.0)
            assert r.pond_type == E and not r.no_flood, (hole, r.notes)
            runs = pd._shore_runs(d, water, None, 2.0, r.pool_m, pd._profile(d, water, None, 2.0, centre, p), p)
            assert len(runs) == 1 and runs[0]["len_m"] >= max(p.min_run_m, 6.0), (hole, [x["len_m"] for x in runs])

    def test_a_hole_over_the_ponds_own_water_hides_neither_dam_nor_volume(self):
        E = pd.T_EMBANKMENT
        # a hole in the terrain over the pond's own water at the dam hides neither the dam nor its volume
        for h, side in ((2.5, 0.35), (4.0, 0.15)):
            z, pond, _o = sh.valley_dam(h=h, aspect=5, side=side, az=0.0)
            whole = pd.analyze_pond(z, pond, 2.0)
            for n in (6, 13, 25):
                d = z.copy()
                d[pond & (np.arange(z.shape[0])[:, None] < np.nonzero(pond)[0].min() + n)] = np.nan
                r = pd.analyze_pond(d, pond, 2.0)
                assert r.pond_type == E and not r.no_flood, (h, n, r.pond_type, r.no_flood_reason)
                assert abs(r.above_grade_m3 / whole.above_grade_m3 - 1.0) < 0.01, (h, n, r.above_grade_m3)
                assert any("has no terrain height" in x for x in r.notes), r.notes
            assert not any("has no terrain height" in x for x in whole.notes), whole.notes

    def test_a_mapped_creek_at_the_toe_does_not_split_the_dam(self):
        E, dem, water = pd.T_EMBANKMENT, self.dem, self.water
        # a mapped creek from the toe down the valley, below the pool, does not split the dam
        for left, right in ((44, 46), (43, 47), (45, 47)):
            creek = np.zeros(dem.shape, bool)
            creek[:50, left:right] = True
            d = dem.copy()
            d[creek] -= 0.3
            r = pd.analyze_pond(d, water, 2.0, other=creek)
            assert r.pond_type == E and not r.no_flood and r.height_m > 2.4, (left, right, r.height_m, r.notes)

    def test_own_water_without_a_height_does_not_join_two_banks(self):
        E = pd.T_EMBANKMENT
        # the pond's own water without a DEM value does not join the two banks of a narrow pond
        for width, row, skew in ((4, 18, 2), (5, 18, 2), (6, 16, 1)):
            d = np.full((80, 81 + width), 101.0)
            pond = np.zeros(d.shape, bool)
            pond[10:70, 40:40 + width] = True
            d[pond] = 100.0
            d[row:row + 2, :39] = d[row + skew:row + skew + 2, 40 + width:] = 97.0
            d[10:24, 40:40 + width] = np.nan
            r = pd.analyze_pond(d, pond, 2.0)
            assert r.pond_type != E, (width, row, r.notes)

    def test_other_water_over_the_whole_foot_leaves_no_stretch(self):
        E, dem, water, p = pd.T_EMBANKMENT, self.dem, self.water, pd.PondParams()
        centre = (float(np.nonzero(water)[0].mean()), float(np.nonzero(water)[1].mean()))
        # other water over the whole foot leaves no toe to read there: no stretch is long enough
        other = np.zeros(dem.shape, bool)
        other[47:50, 40:53] = True                                      # other water across the dam foot
        other &= ~water
        d = dem.copy()
        d[other] = 96.0
        runs = pd._shore_runs(d, water, other, 2.0, 101.5, pd._profile(d, water, other, 2.0, centre, p), p)
        assert all(x["len_m"] < p.min_run_m for x in runs), [x["len_m"] for x in runs]
        r = pd.analyze_pond(d, water, 2.0, other=other)
        assert r.pond_type != E, r.notes


if __name__ == "__main__":
    unittest.main()
