"""DamIT port of DamSafety Runner tests/test_v3170.py (Runner 3.170.0).

A domain_extent thinner than half a cell is refused: the mesh outline is simplified by about
that much, and a thinner box can lose its far end or be cut off from the dam.
"""
from damit_runner.core import hecras_model as hm
from damit_runner.tests._dwr_registry import need_osgeo, test


def _square():
    return hm._polygon([(0.0, 0.0), (1000.0, 0.0), (1000.0, 1000.0), (0.0, 1000.0)])


@test
def v3170_widen_domain_refuses_a_strip_thinner_than_half_a_cell():
    need_osgeo()
    srs = hm.srs_from("EPSG:2265")
    dom, cell = _square(), 100.0
    for thin in (20.0, 35.0, 49.0):
        box = (500.0, 400.0, 3000.0, 400.0 + thin, None)
        try:
            hm.widen_domain(dom, box, srs, cell, dam_xy=(100.0, 100.0), simplify=cell / 4.0)
        except hm.HecRasModelError as e:
            assert "too thin" in str(e) and "a cell wide" in str(e), str(e)
        else:
            raise AssertionError("a {:g} ft strip must be refused".format(thin))


@test
def v3170_widen_domain_takes_a_strip_wider_than_half_a_cell_with_its_far_end():
    need_osgeo()
    srs = hm.srs_from("EPSG:2265")
    dom, cell = _square(), 100.0
    for thick in (55.0, 100.0, 300.0):
        box = (500.0, 400.0, 3000.0, 400.0 + thick, None)
        new, info = hm.widen_domain(dom, box, srs, cell, dam_xy=(100.0, 100.0),
                                    simplify=cell / 4.0)
        piece = hm._dam_piece(new, (100.0, 100.0))
        assert new.GetGeometryCount() == 1, thick
        assert piece.Distance(hm._point(2950.0, 400.0 + 0.5 * thick)) < 1.0, thick
        assert info["area_after"] > info["area_before"] + 0.9 * 2000.0 * thick, info
    new, _ = hm.widen_domain(dom, (500.0, 400.0, 3000.0, 420.0, None), srs, cell,
                             dam_xy=(100.0, 100.0))
    assert new.GetGeometryCount() == 1


from damit_runner.tests._dwr_registry import make_case  # noqa: E402

DamSafetyTests = make_case(__name__)
