"""Whole classify runs for the incomplete mark and the final-class judgment checks.

QGIS-free half: classify + report + last-run snapshot on synthetic receptors.
QGIS half (skipped without QGIS): damit:classify without a structure layer, and a run whose
ND class is held at Medium by a sole-access road.

    python3 damit_hazard/tests/run_tests.py incomplete_and_rests
    QT_QPA_PLATFORM=offscreen <QGIS python> damit_hazard/tests/run_tests.py incomplete_and_rests
"""
import json
import os
import tempfile
import unittest

from _helpers import CAT, CHARTS, core, report, preset, home, road
from damit_hazard.engine import history as HIS, judgment as J


def test_offline_usbr_without_structures_marks_the_report_and_the_snapshot():
    cfg = preset("USBR")
    recs = [road("r", cls="county", aadt=100, depth=0.2)]
    runs = [{"scenario": "S1", "model_dim": "2D", "label": "t", "receptors": recs}]
    res = core.classify(CAT, cfg, runs, evaluated={"structures": False, "roads": True,
                                                   "railroads": True})
    J.apply(res, CAT, cfg, runs, charts=CHARTS)
    md = report.markdown(res, CAT)
    assert res["suggested_label"] == "Low"
    assert "INCOMPLETE (structures)" in md
    d = tempfile.mkdtemp()
    snap = HIS.make_snapshot(res)
    HIS.write_snapshot(d, snap)
    got = HIS.read_snapshot(d)
    assert got["suggested_label"] == "Low" and got["tm11_incomplete"] == ["structures"]
    js = json.loads(report.as_json(res))
    assert js["suggested_label"] == "Low" and js["tm11_incomplete"] == ["structures"]


def test_offline_held_class_does_not_claim_a_drop():
    cfg = preset("ND")
    p1 = home("p1", depth=3.0, vel=1.0, is_911=True)
    p1["lone_address"] = True
    recs = [p1, road("access", cls="county", aadt=50, sole_access=True)]
    runs = [{"scenario": "S3", "model_dim": "2D", "label": "t", "receptors": recs}]
    res = core.classify(CAT, cfg, runs)
    items = J.apply(res, CAT, cfg, runs, charts=CHARTS)
    said = " ".join(i["message"] for i in items)
    assert res["suggested_label"] == "Medium"
    assert "without them Low" not in said, said
    md = report.markdown(dict(res, judgment=items), CAT)
    assert "without them Low" not in md


def test_offline_last_run_lists_changed_layers():
    a = HIS.make_snapshot({"run_date": "t1", "suggested_class": 1, "suggested_label": "Low",
                           "incomplete": ["railroads"], "tm11_incomplete": [],
                           "config": {"preset": "ND"}})
    b = HIS.make_snapshot({"run_date": "t2", "suggested_class": 1, "suggested_label": "Low",
                           "incomplete": ["roads", "railroads"], "tm11_incomplete": ["roads"],
                           "config": {"preset": "ND"}})
    lines, rows = HIS.diff(a, b)
    assert rows and any(r[0] == "not evaluated" for r in rows)
    ref = HIS.reference_compare(
        {"status": "done", "suggested_label": "Low", "suggested_class": 1,
         "incomplete": b["incomplete"], "tm11_incomplete": b["tm11_incomplete"]}, a)
    assert ref["other_layers"] and not ref["mismatch"]
    assert "did not evaluate the same layers" in HIS.reference_text(ref)


def _qgis():
    try:
        from qgis.core import QgsApplication  # noqa: F401
    except Exception as e:
        raise unittest.SkipTest("QGIS not available: {}".format(e))


def test_qgis_usbr_without_structures_says_incomplete():
    _qgis()
    from test_qgis_classify import _app, _alg_run, _rasters, _layers
    _app()
    d = tempfile.mkdtemp(prefix="damit_inc_")
    dep, vel = _rasters(d)
    _s, _p, r = _layers(d)
    from damit_hazard.engine import catalog as C
    pids = [None] + list(C.load()["presets"])
    out = os.path.join(d, "out")
    res = _alg_run({"PRESET": pids.index("USBR"), "PRESET_ID": "USBR", "RUN_SCENARIO": 1,
                    "MODEL_DIM": 0, "DEPTH": dep, "VELOCITY": vel, "METRES": True,
                    "ROADS": r, "OUTPUT": out, "DAM_NAME": "no-structures",
                    "ONLINE_ADDRESS_POINTS": False})
    assert res["CLASS"] == "Low", res
    assert "INCOMPLETE" in (res.get("INCOMPLETE") or "") or \
        "structures" in (res.get("TM11_INCOMPLETE") or ""), res
    md = open(res["REPORT"], encoding="utf-8").read()
    assert "INCOMPLETE" in md and "minimum" in md
    snap = HIS.read_snapshot(out)
    assert snap["suggested_label"] == "Low"
    assert "structures" in (snap.get("tm11_incomplete") or snap.get("incomplete") or [])
    # CLASS stays the bare word
    assert "INCOMPLETE" not in res["CLASS"]


def test_qgis_second_run_compares_incomplete_lists():
    _qgis()
    from test_qgis_classify import _app, _alg_run, _rasters, _layers
    _app()
    d = tempfile.mkdtemp(prefix="damit_last_")
    dep, vel = _rasters(d)
    s, p, r = _layers(d)
    from damit_hazard.engine import catalog as C
    pids = [None] + list(C.load()["presets"])
    out = os.path.join(d, "out")
    base = {"PRESET": pids.index("ND"), "RUN_SCENARIO": 3, "MODEL_DIM": 0,
            "DEPTH": dep, "VELOCITY": vel, "METRES": True, "OUTPUT": out,
            "DAM_NAME": "last", "ONLINE_ADDRESS_POINTS": False}
    first = _alg_run(dict(base, STRUCTURES=s, FACILITIES=p, ROADS=r))
    assert first["CLASS"]
    second = _alg_run(dict(base, ROADS=r))          # structures not given this time
    md = open(second["REPORT"], encoding="utf-8").read()
    assert "Compared with the last run" in md
    assert "not evaluated" in md or "DIFFERENT" in md or "INCOMPLETE" in md
