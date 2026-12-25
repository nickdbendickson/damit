"""The incomplete mark is stored beside the bare class word: the last-run snapshot, the
comparison with the last run, and a reference-run check. Older snapshots without the field
still compare without a false change. QGIS-free.

    python3 damit_hazard/tests/run_tests.py incomplete_surfaced
"""
import json
import os
import shutil
import tempfile

from damit_hazard.engine import history as HIS
from damit_hazard.engine.incomplete import incomplete_text, marked_class


def _snap(label="Low", cls=1, incomplete=(), tm11=(), time="2026-12-01T10:00:00"):
    return {"version": HIS.SNAPSHOT_VERSION, "time": time, "preset": "USBR",
            "suggested_class": cls, "suggested_label": label,
            "incomplete": list(incomplete),
            "tm11_incomplete": None if tm11 is None else list(tm11)}


def test_one_wording():
    assert incomplete_text(["structures", "roads"]) == "INCOMPLETE (structures, roads)"
    assert marked_class("Low", ["roads"]) == "Low - INCOMPLETE (roads)"
    assert marked_class("Low", []) == "Low"
    assert marked_class(None, ["roads"]) is None


def test_snapshot_keeps_the_bare_class_word():
    snap = HIS.make_snapshot({
        "run_date": "t", "suggested_class": 1, "suggested_label": "Low",
        "incomplete": ["structures"], "tm11_incomplete": ["structures"],
        "config": {"preset": "USBR"}, "nid_id": "ND00199"})
    assert snap["suggested_label"] == "Low"
    assert snap["tm11_incomplete"] == ["structures"]
    assert HIS.tm11_incomplete(snap) == ["structures"]
    old = dict(snap)
    old.pop("tm11_incomplete")
    old["incomplete"] = ["roads", "railroads"]
    assert HIS.tm11_incomplete(old) == ["roads"]
    very_old = {"suggested_label": "Low"}
    assert HIS.tm11_incomplete(very_old) is None


def test_comparison_lists_a_changed_not_evaluated_list():
    lines, rows = HIS.diff(_snap(), _snap(incomplete=["roads"], tm11=["roads"]))
    assert any(r[0] == "not evaluated" for r in rows), rows
    assert any(r[0] == "TM 11 not evaluated" for r in rows), rows
    assert "INCOMPLETE (roads)" in lines[0]


def test_old_snapshot_gives_no_false_change():
    now = _snap(incomplete=["roads"], tm11=["roads"])
    old = _snap(incomplete=["roads"], tm11=["roads"])
    old.pop("tm11_incomplete")
    lines, rows = HIS.diff(old, now)
    # tm11 list inferred from incomplete less railroads: same roads, no TM 11 row
    assert not any(r[0] == "TM 11 not evaluated" for r in rows), rows
    very_old = {"suggested_label": "Low", "suggested_class": 1, "time": "old"}
    lines, rows = HIS.diff(very_old, _snap())
    assert rows == [], rows
    lines, rows = HIS.diff(_snap(), _snap())
    assert rows == [] and "No differences." in "\n".join(lines)


def test_snapshot_round_trip():
    d = tempfile.mkdtemp()
    try:
        snap = _snap(incomplete=["structures"], tm11=["structures"])
        HIS.write_snapshot(d, snap)
        got = HIS.read_snapshot(d)
        assert got["suggested_label"] == "Low" and got["incomplete"] == ["structures"]
        path = HIS.snapshot_path(d)
        assert os.path.isfile(path)
        with open(path, encoding="utf-8") as fh:
            json.load(fh)
    finally:
        shutil.rmtree(d, ignore_errors=True)


def test_reference_run_on_other_layers_is_not_the_same():
    last = _snap(incomplete=["railroads"], tm11=[])
    same = HIS.reference_compare(
        {"status": "done", "suggested_label": "Low", "suggested_class": 1,
         "incomplete": ["railroads"], "tm11_incomplete": []}, last)
    assert not same["mismatch"] and not same["other_layers"]
    assert "the same as the last run" in HIS.reference_text(same)
    other = HIS.reference_compare(
        {"status": "done", "suggested_label": "Low", "suggested_class": 1,
         "incomplete": ["roads", "railroads"], "tm11_incomplete": ["roads"]}, last)
    assert not other["mismatch"] and other["other_layers"]
    text = HIS.reference_text(other)
    assert "did not evaluate the same layers" in text
    assert "the same as the last run" not in text
    # an old snapshot: layers not known, so not compared
    old = {"suggested_label": "Low", "suggested_class": 1, "time": "old"}
    unk = HIS.reference_compare(
        {"status": "done", "suggested_label": "Low", "suggested_class": 1,
         "incomplete": ["roads"], "tm11_incomplete": ["roads"]}, old)
    assert not unk["other_layers"]
    differ = HIS.reference_compare(
        {"status": "done", "suggested_label": "High", "suggested_class": 3,
         "incomplete": [], "tm11_incomplete": []}, last)
    assert differ["mismatch"]
    assert "not reproduced" in HIS.reference_text(differ)
