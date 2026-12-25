"""USBR / TM-11 (and the ND class) say INCOMPLETE when a needed layer was not evaluated.
The class ordinal and the bare suggested_label stay as they are. Railroads do not mark TM-11.
Synthetic receptors only.

    python3 damit_hazard/tests/run_tests.py tm11_incomplete
"""
from _helpers import CAT, C, core, report, run, preset, home, road


EVAL_ALL = {"structures": True, "roads": True, "railroads": True}


def _usbr(recs, evaluated, scenario="S1"):
    runs = [{"scenario": scenario, "model_dim": "2D", "receptors": recs, "label": "test"}]
    return core.classify(CAT, preset("USBR"), runs, evaluated=evaluated)


def test_usbr_without_structures_is_incomplete():
    res = _usbr([road("r", cls="county", aadt=100, depth=0.2)],
                {"structures": False, "roads": True, "railroads": True})
    assert res["suggested_label"] == "Low" and res["suggested_class"] == 1
    assert res["tm11_incomplete"] == ["structures"], res["tm11_incomplete"]
    assert res["suggested_label_marked"] == "Low - INCOMPLETE (structures)"
    assert "minimum" in res["incomplete_note"]
    md = report.markdown(res, CAT)
    assert "Low - INCOMPLETE (structures)" in md
    assert "lives in jeopardy and the class are a minimum" in md


def test_usbr_roads_not_evaluated():
    res = _usbr([home("h", depth=6.5, vel=1.0, occupants=9)],
                {"structures": True, "roads": False, "railroads": True})
    assert res["suggested_class"] == 3
    assert "roads" in res["tm11_incomplete"]
    assert res["suggested_label"] == "High"
    assert "INCOMPLETE (roads)" in res["suggested_label_marked"]


def test_railroads_do_not_mark_tm11():
    res = _usbr([home("h", depth=6.5, vel=1.0, occupants=3)],
                {"structures": True, "roads": True, "railroads": False})
    assert res["tm11_incomplete"] == []
    assert "INCOMPLETE" not in (res["suggested_label_marked"] or "")
    # ND does use railroads (M9a)
    nd = core.classify(CAT, preset("ND"),
                       [{"scenario": "S3", "model_dim": "2D", "label": "t",
                         "receptors": [home("h", depth=6.5, vel=1.0)]}],
                       evaluated={"structures": True, "roads": True, "railroads": False})
    assert nd["incomplete"] == ["railroads"]
    assert nd["tm11_incomplete"] == []
    assert nd["suggested_label"] == "High"
    assert nd["suggested_label_marked"] == "High - INCOMPLETE (railroads)"


def test_fully_evaluated_text_is_unchanged():
    recs = [home("h", depth=6.5, vel=1.0, occupants=3), road("r", cls="county", aadt=100)]
    plain = run(preset("USBR"), recs)
    marked = core.classify(CAT, preset("USBR"),
                           [{"scenario": "S1", "model_dim": "2D", "receptors": recs, "label": "test"}],
                           evaluated=EVAL_ALL)
    assert marked["suggested_class"] == plain["suggested_class"]
    assert marked["suggested_label"] == plain["suggested_label"]
    assert marked["incomplete"] == [] and marked["tm11_incomplete"] == []
    assert marked["suggested_label_marked"] == marked["suggested_label"]
    md = report.markdown(marked, CAT)
    assert "INCOMPLETE" not in md.split("## Driving")[0]


def test_failed_structures_mark_the_class():
    recs = [home("h", depth=0.0)]
    res = core.classify(CAT, preset("USBR"),
                        [{"scenario": "S1", "model_dim": "2D", "receptors": recs, "label": "t"}],
                        evaluated=EVAL_ALL, structs_failed=1)
    assert res["tm11_incomplete"] == ["structures (1 could not be evaluated)"]
    assert "INCOMPLETE (structures (1 could not be evaluated))" in res["suggested_label_marked"]


def test_engine_call_without_evaluated_does_not_invent_a_mark():
    res = run(preset("USBR"), [home("h", depth=6.5, vel=1.0, occupants=3)])
    assert res["suggested_label_marked"] == res["suggested_label"]
    assert res["incomplete"] == []


def test_helpers():
    from damit_hazard.engine.incomplete import incomplete_text, marked_class, tm11_incomplete
    assert incomplete_text(["structures", "roads"]) == "INCOMPLETE (structures, roads)"
    assert marked_class("Low", ["roads"]) == "Low - INCOMPLETE (roads)"
    assert marked_class("Low", []) == "Low"
    assert tm11_incomplete(["roads", "railroads"]) == ["roads"]
    assert C.canonical_preset(CAT, "USBR_TM11") == "USBR"
