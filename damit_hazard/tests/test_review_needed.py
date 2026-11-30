"""Receptors needing review (0.7.0): footprint offsets, wet address points with no footprint, unrecorded occupancy,
and the engineer's occupancy / vintage ruling. Pure Python."""
import json
import os
import tempfile

from _helpers import ROOT  # noqa: F401
from damit_hazard.engine import core
from damit_hazard.engine import habitable_review as HR
from damit_hazard.engine import review_needed as RN


def _s(i, **kw):
    r = {"id": "s{}".format(i), "kind": "structure", "depth_ft": 0.0}
    r.update(kw)
    return r


def test_footprint_offset_only_when_depth_or_wet_state_differs():
    dry_pt = _s(1, depth_ft=0.0, footprint_alt={"depth_ft": 3.2}, footprint_offset_m=14.7)
    same = _s(2, depth_ft=2.0, footprint_alt={"depth_ft": 2.4}, footprint_offset_m=6.0)
    big = _s(3, depth_ft=2.0, footprint_alt={"depth_ft": 3.5}, footprint_offset_m=6.0)
    got = {e["id"]: [x["code"] for x in e["reasons"]] for e in RN.collect([dry_pt, same, big])}
    assert got == {"s1": ["footprint_offset"], "s3": ["footprint_offset"]}
    msg = RN.reasons(dry_pt)[0][1]
    assert "14.7 m" in msg and "0.0 ft at the point" in msg and "3.2 ft on the footprint" in msg


def test_wet_address_point_without_footprint_and_unrecorded_occupancy():
    pts = [_s(1, is_911=True, depth_ft=0.9, usa_struct_match="none"),       # Absaraka 519 8th St N
           _s(2, is_911=True, depth_ft=0.9, usa_struct_match="near"),
           _s(3, is_911=True, depth_ft=0.0, usa_struct_match="none"),
           _s(4, type="mobile_home", depth_ft=1.5),
           _s(5, type="mobile_home", depth_ft=1.5, occupancy="overnight"),
           _s(6, suggested_type="campground", depth_ft=0.5),
           {"id": "r1", "kind": "road", "depth_ft": 4.0, "is_911": True, "usa_struct_match": "none"}]
    got = {e["id"]: [x["code"] for x in e["reasons"]] for e in RN.collect(pts, usa_tol_m=12.0)}
    assert got == {"s1": ["address_no_footprint"], "s4": ["occupancy_unrecorded"], "s6": ["occupancy_unrecorded"]}
    assert [e["id"] for e in RN.collect(pts)] == ["s4", "s1", "s6"]                  # wettest first
    assert RN.summary(RN.collect(pts)) == {"address_no_footprint": 1, "occupancy_unrecorded": 2}


def test_a_ruling_takes_a_structure_off_the_list():
    r = _s(1, is_911=True, depth_ft=0.9, usa_struct_match="none")
    assert RN.reasons(r)
    assert not RN.reasons(dict(r, reviewed_habitable=False))
    assert not RN.reasons(dict(r, review_occupancy="vacant"))


def test_alt_runs_swaps_only_flagged_hydraulics_and_marks_class_change():
    runs = [{"scenario": "S", "receptors": [
        _s(1, depth_ft=0.0, velocity_fps=0.0, footprint_alt={"depth_ft": 3.0, "velocity_fps": 2.0}),
        _s(2, depth_ft=1.0, footprint_alt={"depth_ft": 5.0})]}]
    alt, n = RN.alt_runs(runs, ["s1"])
    assert n == 1 and alt[0]["receptors"][0]["depth_ft"] == 3.0 and alt[0]["receptors"][0]["velocity_fps"] == 2.0
    assert alt[0]["receptors"][1]["depth_ft"] == 1.0 and runs[0]["receptors"][0]["depth_ft"] == 0.0
    needs = RN.collect(runs[0]["receptors"])
    RN.mark_class_change(needs, "Low", "High")
    assert [x["code"] for x in needs[0]["reasons"]] == ["footprint_offset", "footprint_offset_class"]
    assert "(Low -> High)" in needs[0]["reasons"][1]["message"]


def test_sign_off_occupancy_and_vintage():
    d = tempfile.mkdtemp()
    p = os.path.join(d, "habitable_review.json")
    HR.sign_off(p, ["nsi:7"], None, "A. Engineer", occupancy="Vacant", vintage="1978")
    HR.sign_off(p, ["nsi:8"], True, "A. Engineer", occupancy="overnight")
    with open(p, encoding="utf-8") as fh:
        rv = json.load(fh)["reviews"]
    assert rv["nsi:7"] == {"reviewed_habitable": False, "decided_by": "A. Engineer",
                           "decided_on": rv["nsi:7"]["decided_on"], "note": "", "occupancy": "vacant",
                           "vintage": "1978"}
    assert rv["nsi:8"]["reviewed_habitable"] is True and rv["nsi:8"]["occupancy"] == "overnight"
    for bad in ({"habitable": True, "occupancy": "vacant"}, {"habitable": None, "occupancy": "sometimes"}):
        try:
            HR.sign_off(p, ["nsi:9"], bad["habitable"], "A. Engineer", occupancy=bad["occupancy"])
        except ValueError:
            pass
        else:
            raise AssertionError(bad)


def test_vacant_occupancy_is_not_habitable_under_the_legacy_rule():
    r = {"id": "s1", "kind": "structure", "type": "mobile_home", "struct_key": "nsi:7"}
    types = ["home", "mobile_home"]
    assert core.habitable_basis(dict(r), types)[0] is True
    HR.apply([r], {"nsi:7": {"reviewed_habitable": False, "occupancy": "vacant", "vintage": "1978"}})
    assert r["review_occupancy"] == "vacant" and r["occupancy"] == "vacant" and r["vintage"] == "1978"
    assert core.habitable_basis(r, types)[0] is False
