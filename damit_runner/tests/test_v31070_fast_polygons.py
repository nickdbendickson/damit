"""DamIT port of DamSafety Runner tests/run_tests.py polygons_match_the_plain_hole_search (DWR_Plugins
4a51e065, Runner 3.107.0), run by unittest through damit_runner/tests/_dwr_registry.py. The test body
is DamSafety's; only import paths changed.

DWR 3.107.0 / DamIT Runner 0.16.0 matches each hole to its outer ring through a bucket grid of the
outers' boxes and a whole-ring ray cast: on speckled masks with nested islands and lakes the polygons
are exactly what the old search (every outer, smallest first, conditioning.points_in_polygon) gave.
A second call with the same mask returns the cached answer."""
import numpy as np

from damit_runner.core.grid import Grid
from damit_runner.tests._dwr_registry import test


@test
def polygons_match_the_plain_hole_search():
    from damit_runner.core import products
    from damit_runner.core import conditioning as cond
    rng = np.random.default_rng(7)
    for trial in range(4):
        ny, nx = 90, 120
        c = rng.standard_normal((7, 9))
        f = np.kron(c, np.ones((15, 15)))[:ny, :nx] + 0.6 * rng.standard_normal((ny, nx))
        a = f > 0.2
        a[30:60, 40:80] = True              # a lake with an island with a pond in it
        a[36:54, 48:72] = False
        a[40:50, 54:66] = True
        a[44:46, 58:60] = False
        g = Grid(np.zeros((ny, nx)), 1000.0, 5000.0, 2.0)
        for mc, simp in ((1, 0.0), (2, 0.8), (4, 1.0)):
            products._POLY_CACHE.clear()
            got = products.mask_polygons(g, a, min_cells=mc, simplify=simp)
            # the old search, on the same rings
            rings = []
            for outer, holes in got:
                rings.append(outer)
                rings.extend(holes)
            outers = sorted(((o[:-1], abs(products._area(o[:-1]))) for o, _h in got),
                            key=lambda t: t[1])
            want = {id(o): [] for o, _a in outers}
            for _o, hs in got:
                for h in hs:
                    p = h[0]
                    for o, _a in outers:
                        if cond.points_in_polygon([p[0]], [p[1]], o)[0]:
                            want[id(o)].append(h)
                            break
            for (o, _a) in outers:
                mine = [hs for oo, hs in got if np.array_equal(oo[:-1], o)][0]
                assert len(mine) == len(want[id(o)]), (trial, mc, simp)
                for x, y in zip(mine, want[id(o)]):
                    assert np.array_equal(x, y), (trial, mc, simp)
            assert products.mask_polygons(g, a, min_cells=mc, simplify=simp) is got
            assert products.mask_polygons(g, a, min_cells=mc, simplify=simp + 0.1) is not got


from damit_runner.tests._dwr_registry import make_case  # noqa: E402

DamSafetyTests = make_case(__name__)
