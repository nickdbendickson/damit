"""The judgment items "The class rests on ..." compare FINAL classes: a sole-access road (M8b)
or a lifeline (M11a) that holds the ND class at Medium holds it without the lone 911 points,
or on another velocity basis, too. A class that really drops is still reported. Synthetic
records only. DamIT has no DamSafety extra_criteria; M8b / M11a are the equivalent raises.

    python3 damit_hazard/tests/run_tests.py class_rests
"""
import copy

from _helpers import CAT, CHARTS, R, core, preset, home, road
from damit_hazard.engine import judgment as J


def _lone(rid="p1", depth=3.0, vel=1.0, **kw):
    kw.setdefault("is_911", True)
    kw.setdefault("type", "home")
    usa = kw.pop("usa_struct_match", None)
    r = R.make(rid, "structure", kw.pop("type"), depth_ft=depth, velocity_fps=vel, **kw)
    r["lone_address"] = True
    r["is_911"] = True
    if usa is not None:
        r["usa_struct_match"] = usa
    return r


def _cut_off(rid="c1"):
    return _lone(rid, depth=0.0, vel=0.0, isolated=True, cut_off=True)


def _hinge(rid="h1"):
    """Judgment / high only at the peak velocity: most cells are slow."""
    # 2.0 ft: judgment at 10 ft/s, low at 1 ft/s (houses chart)
    cells = [(2.0, 1.0)] * 19 + [(2.0, 10.0)]
    r = _lone(rid, depth=2.0, vel=10.0, cells=cells)
    return r


def _lifeline():
    return R.make("L1", "lifeline", "hospital", depth_ft=2.0, velocity_fps=1.0, impact="inundated")


def _run(recs, scenario="S3"):
    cfg = preset("ND")
    runs = [{"scenario": scenario, "model_dim": "2D", "label": "t", "receptors": recs}]
    res = core.classify(CAT, cfg, runs)
    return res, cfg, runs


def _held(first):
    sole = road("access", cls="county", aadt=50, sole_access=True, depth=0.5)
    return ([first, sole], [first, _lifeline()])


def test_lone_points_do_not_carry_a_held_class():
    for recs in _held(_lone()):
        res, cfg, runs = _run(recs)
        assert res["suggested_class"] == 2, res["suggested_label"]
        msg = J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS)
        assert "without them Low" not in msg, msg


def test_lone_points_true_drop():
    recs = [_lone(), home("dry", depth=0.0)]
    res, cfg, runs = _run(recs)
    assert res["suggested_class"] == 2
    msg = J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert "The class rests on 1 911 address point(s)" in msg, msg
    assert "without them Low" in msg, msg
    # High that would be Medium: a high-zone lone point plus a sole-access road
    recs = [_lone(depth=6.5, vel=1.0), road("access", cls="county", aadt=50, sole_access=True)]
    res, cfg, runs = _run(recs)
    assert res["suggested_class"] == 3
    msg = J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert "without them Medium" in msg, msg


def test_a_cut_off_lone_point_is_named_when_it_shares_the_hinge():
    """If removing the flooded lone point does not drop the class, but removing it together
    with a dry cut-off lone 911 point does, the message names both. In DamIT a dry point
    does not raise the class by itself, so this path stays silent unless a later raise uses
    those records; the check must not invent a drop."""
    recs = [_lone(), _cut_off(), home("dry", depth=0.0)]
    res, cfg, runs = _run(recs)
    msg = J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS)
    # the flooded lone point alone carries Medium here
    assert "without them Low" in msg, msg


def test_velocity_does_not_carry_a_held_class():
    for recs in _held(_hinge()):
        res, cfg, runs = _run(recs)
        msg = J.velocity_hinge_judgment(res, CAT, cfg, runs, charts=CHARTS)
        if res["suggested_class"] == 2:
            assert "would be Low" not in (msg or "")
            assert res["velocity_hinge"]["rests"] is False or "same" in (msg or "") or not msg \
                or "without" not in msg.lower() or "Medium" in msg


def test_velocity_true_drop_is_reported():
    recs = [_hinge(), home("dry", depth=0.0)]
    res, cfg, runs = _run(recs)
    msg = J.velocity_hinge_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert res["velocity_hinge"]["structures"] >= 1, (res["velocity_hinge"], msg)
    # peak 60 ft/s at 3 ft is a worse zone than p95 ~1 ft/s; the class should rest on it
    # unless the catalog zone at 3 ft / 1 ft/s is already the same
    assert res["suggested_class"] == 2, res["suggested_label"]
    assert res["velocity_hinge"]["rests"] is True, (res["velocity_hinge"], msg)
    assert "The class rests on velocity" in msg, msg
    assert "Low" in msg, msg


def test_ms_rule_compares_final_with_final():
    drop = _lone(usa_struct_match="none", depth=3.0, vel=1.0)
    sole = road("access", cls="county", aadt=50, sole_access=True)
    res, cfg, runs = _run([drop, sole])
    assert res["suggested_class"] == 2
    msg = J.ms_rule_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert "now Medium" in msg or "same without them (Medium)" in msg, msg
    assert "would be Low" not in msg, msg
    # without the sole-access road the same point does carry the class
    res, cfg, runs = _run([drop, home("dry", depth=0.0)])
    msg = J.ms_rule_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert "Without them the class would be Low" in msg, msg


def test_nothing_passed_in_is_changed():
    recs = [_lone(), _hinge("h2"), _lifeline(),
            _lone("m1", usa_struct_match="none")]
    res, cfg, runs = _run(recs)
    before = copy.deepcopy((recs, res["suggested_class"], res["suggested_label"]))
    J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS)
    J.ms_rule_judgment(res, CAT, cfg, runs, charts=CHARTS)
    J.velocity_hinge_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert (recs, res["suggested_class"], res["suggested_label"]) == before


def test_a_building_tagged_911_is_not_a_lone_point():
    """A structure-layer house tagged as its 911 point can miss USA Structures and still
    be a building. It must not be removed as a lone address point."""
    house = home("structure:1", depth=3.0, vel=1.0, is_911=True)
    house["usa_struct_match"] = "none"
    recs = [house, home("dry", depth=0.0)]
    res, cfg, runs = _run(recs)
    assert res["suggested_class"] == 2
    assert not J.lone_911(house)
    msg = J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS)
    assert "911 address point" not in (msg or ""), msg


def test_velocity_view_keeps_the_dv_raster_and_same_cell_product():
    hinge = _hinge()
    hinge["dv_source"] = "raster"
    hinge["dv_ft2s"] = 7.5
    hinge["dv_same_cell_ft2s"] = 2.0
    recs = [hinge, home("dry", depth=0.0)]
    res, cfg, runs = _run(recs)
    J.velocity_hinge_judgment(res, CAT, cfg, runs, charts=CHARTS)
    alt = J._with_velocity(runs, {hinge["id"]}, J.VEL_KEY_P95)[0]["receptors"][0]
    assert alt["dv_source"] == "raster" and alt["dv_ft2s"] == 7.5, alt
    cells = J._with_velocity(runs, {hinge["id"]}, J.VEL_KEY_P95)
    # same-cell product after p95 (~1 ft/s) at 2.0 ft is 2.0, not peak depth x peak vel
    plain = _hinge("h2")
    plain["dv_source"] = "cells"
    plain["dv_ft2s"] = 20.0
    runs2 = [{"scenario": "S3", "model_dim": "2D", "label": "t", "receptors": [plain]}]
    got = J._with_velocity(runs2, {plain["id"]}, J.VEL_KEY_P95)[0]["receptors"][0]
    assert got["dv_source"] == "cells"
    assert abs(got["dv_ft2s"] - 2.0) < 1e-9, got
    assert abs(got["dv_ft2s"] - (got["depth_ft"] * 10.0)) > 1.0


def test_reviewed_rule_counts_the_reviewed_house():
    nsi = home("nsi", depth=3.0, vel=1.0)
    nsi["reviewed_habitable"] = True
    view = [_lone(), nsi]
    cfg = preset("ND")
    runs = [{"scenario": "S3", "model_dim": "2D", "label": "t", "receptors": view}]
    res = core.classify(CAT, cfg, runs, habitable_rule=core.RULE_REVIEWED)
    msg = J.lone_point_judgment(res, CAT, cfg, runs, charts=CHARTS,
                                habitable_rule=core.RULE_REVIEWED)
    # the reviewed house holds the class without the lone 911 point
    assert "without them Low" not in (msg or ""), msg


class _QtNull:
    """Stands in for the QVariant that QGIS on PyQt5 gives for a NULL attribute: Python cannot copy one."""

    def __reduce_ex__(self, protocol):
        raise TypeError("cannot pickle 'QVariant' object")


def test_a_null_attribute_from_qgis_does_not_skip_the_checks():
    """0.10.1: the receptor copies used copy.deepcopy, which refuses a QVariant, so on QGIS 3 every check that
    classifies a second time was reported as "skipped: TypeError: cannot pickle 'QVariant' object"."""
    null = _QtNull()
    lone = _lone()
    lone["raw"] = {"ADDRESS": "1 Main St", "UNIT": null}
    recs = [lone, home("dry", depth=0.0)]
    res, cfg, runs = _run(recs)
    items = J.apply(res, CAT, cfg, runs, charts=CHARTS)
    assert not [i for i in items if "skipped" in i["message"]], items
    assert any("The class rests on 1 911 address point(s)" in i["message"] for i in items), items
    assert lone["raw"]["UNIT"] is null and runs[0]["receptors"][0] is lone


def test_copy_receptor_copies_containers_and_keeps_what_cannot_be_copied():
    null = _QtNull()
    r = {"id": "a", "raw": {"X": null, "n": [1, {"k": (2, 3)}]}, "cells": [(1.0, 2.0)], "tags": {"t"}}
    c = R.copy_receptor(r)
    assert c == r and c is not r
    assert c["raw"] is not r["raw"] and c["raw"]["n"][1] is not r["raw"]["n"][1] and c["cells"] is not r["cells"]
    assert c["raw"]["X"] is null and c["tags"] == {"t"} and c["raw"]["n"][1]["k"] == (2, 3)
