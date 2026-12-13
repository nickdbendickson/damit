"""DamIT port of the pure-function half of DamSafety Runner tests/test_grok31_outflow_extend.py
(DWR_Plugins 54d1a8e5, Runner 3.163.0). The test body is DamSafety's; only the import paths changed.
The end-to-end tests there stub LISFLOOD-FP through DamSafety's test_v320 fixture, which DamIT
does not carry."""
from damit_runner.tests._dwr_registry import test


@test
def edge_extension_reason_names_depth_outflow_or_both():
    """The phrase used by the log and the report. A shallow edge is not called deeper than the
    tolerance. Absaraka ND00199 pass 1 was the east edge at 0.95 ft with 22.85% outflow."""
    from damit_runner.core import workflow as wf
    shallow = wf.edge_extension_reason([], ["E"], 1.0, 22.85, 5.0, {"E": 0.95})
    assert shallow == ("E over the 5% outflow rule (22.85% of the breach volume left the model; "
                       "max depth 0.95 ft, not over 1.0 ft)"), shallow
    assert "deeper than" not in shallow
    # a near-integer percentage is not rounded to a whole number
    near = wf.edge_extension_reason([], ["E"], 1.0, 22.96, 5.04, {"E": 0.95})
    assert near == ("E over the 5.04% outflow rule (22.96% of the breach volume left the model; "
                    "max depth 0.95 ft, not over 1.0 ft)"), near

    deep = wf.edge_extension_reason(["E"], [], 1.0, 2.0, 5.0, {"E": 2.0})
    assert deep == "E deeper than 1.0 ft", deep
    assert "outflow rule" not in deep

    both = wf.edge_extension_reason(["E"], ["E"], 1.0, 30.0, 5.0, {"E": 2.0})
    assert both == ("E deeper than 1.0 ft and over the 5% outflow rule "
                    "(30% of the breach volume left the model)"), both
    assert "not over" not in both

    mixed = wf.edge_extension_reason(["N"], ["E"], 1.0, 30.0, 5.0, {"N": 1.2, "E": 0.90})
    assert mixed == ("N deeper than 1.0 ft; E over the 5% outflow rule "
                     "(30% of the breach volume left the model; max depth 0.90 ft, not over "
                     "1.0 ft)"), mixed
    assert "E deeper than" not in mixed
    # equal to the tolerance is not 'deeper than' and not 'under'
    tied = wf.edge_extension_reason([], ["W"], 1.0, 30.0, 5.0, {"W": 1.0})
    assert tied.startswith("W over the 5% outflow rule") and "max depth 1.00 ft, not over 1.0 ft" \
        in tied and "deeper than" not in tied, tied
    assert wf.edge_extension_reason(["N", "S"], [], 1.0) == "N, S deeper than 1.0 ft"
    assert wf.edge_over_labels({"edges_over_outflow": ["E"], "edges_over_both": []},
                               ["E"]) == "E (outflow)"
    assert wf.edge_over_labels({"edges_over_outflow": [], "edges_over_both": ["E"]},
                               ["E"]) == "E (depth and outflow)"
    assert wf.edge_over_labels({"edges_over_outflow": [], "edges_over_both": []},
                               ["N"]) == "N (depth)"
    assert wf.edge_over_labels({}, ["E"]) == "E"          # a record from before the labels
    # edges_over_outflow predates edges_over_both and listed only the shallow edges, so a
    # rebuilt report of an older run keeps the bare letters
    assert wf.edge_over_labels(
        {"edges_over_outflow": ["E"], "edges_over_tolerance": ["N", "E"]},
        ["N", "E"]) == "N, E"
    assert wf.edge_over_labels({"edges_over_outflow": []}, []) == "none"


from damit_runner.tests._dwr_registry import make_case  # noqa: E402

DamSafetyTests = make_case(__name__)
