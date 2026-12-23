"""DamIT Hazard 0.9.1 / Catalog 0.2.1 (audit 2026-12-19, #293): the Catalog evaluator's R2 occupancy presumption
and the Hazard engine's habitability rule name the same occupancy values.

The two engines are required to agree (tests/test_hazard_screener_agree.py), but that test's homes carry an explicit
habitable = True, so the Catalog evaluator's tuple missing "regular" (core.OCCUPANCY_HABITABLE has it) went unseen:
a regularly occupied structure scored habitable = False in the Screener and the suggested class came out too low.
QGIS-free.

    python3 damit_hazard/tests/run_tests.py r2_occupancy
"""
import os
import sys

from _helpers import ROOT, core

if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
from damit_catalog import evaluate as E  # noqa: E402

assert os.path.isdir(os.path.join(ROOT, "damit_catalog"))


def test_same_vocabulary_as_the_hazard_engine():
    assert tuple(E.OCCUPANCY_HABITABLE) == tuple(core.OCCUPANCY_HABITABLE)
    assert "regular" in E.OCCUPANCY_HABITABLE


def test_r2_and_habitable_basis_agree_on_every_documented_value():
    for occ in core.OCCUPANCY_HABITABLE + core.OCCUPANCY_NOT_OCCUPIED:
        rec = {"id": "s", "receptor_type": "structure", "occupancy": occ, "type": "shed"}
        r2 = E._apply_r2([rec], [])[0]["habitable"]
        hazard, _basis = core.habitable_basis({"type": "shed", "occupancy": occ}, ())
        assert r2 is hazard, (occ, r2, hazard)
