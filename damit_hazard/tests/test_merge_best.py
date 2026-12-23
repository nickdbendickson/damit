"""DamIT Hazard 0.9.1 (audit 2026-12-19, #292): the multi-run best-depth merge survives a receptor that is
unsampled in one run and wet in another.

damit:classify with EXTRA_RUNS keeps, per receptor id, the record with the deepest depth across the runs. A
structure outside run 1's depth raster carries blank_hydraulics' depth_ft = None; the inline loop kept that record
and then evaluated run 2's `5.0 > None`, a TypeError that failed the whole classification - the small-extent run
followed by a larger (PMF) run that EXTRA_RUNS exists for. The merge is receptors.merge_best. QGIS-free.

    python3 damit_hazard/tests/run_tests.py merge_best
"""
from _helpers import R


def _unsampled(rid):
    """What sampling returns for a receptor outside the run's rasters: attributes, blank hydraulics, no depth."""
    return R.from_attributes(rid, "structure", {"type": "home"},
                             {"sampled": False, "in_domain": False, "sampling": "outside the raster"})


def _recs_of(best):
    return {rid: (r.get("depth_ft"), r.get("sampled")) for rid, r in best.items()}


def test_unsampled_then_wet_takes_the_wet_record():
    best = {}
    R.merge_best(best, [_unsampled("structure:1"), R.make("structure:2", depth_ft=1.0)])
    R.merge_best(best, [R.make("structure:1", depth_ft=5.0), R.make("structure:2", depth_ft=0.5)])
    assert _recs_of(best) == {"structure:1": (5.0, True), "structure:2": (1.0, True)}


def test_wet_then_unsampled_keeps_the_wet_record():
    best = {}
    R.merge_best(best, [R.make("structure:1", depth_ft=2.0)])
    R.merge_best(best, [_unsampled("structure:1")])
    assert best["structure:1"]["depth_ft"] == 2.0


def test_unsampled_in_every_run_is_still_listed_once():
    best = {}
    R.merge_best(best, [_unsampled("structure:1")])
    R.merge_best(best, [_unsampled("structure:1")])
    assert list(best) == ["structure:1"] and best["structure:1"]["depth_ft"] is None


def test_deeper_run_wins_and_ties_keep_the_first():
    first = R.make("road:7", "road", depth_ft=3.0)
    best = {}
    R.merge_best(best, [first])
    R.merge_best(best, [R.make("road:7", "road", depth_ft=3.0)])
    assert best["road:7"] is first
    R.merge_best(best, [R.make("road:7", "road", depth_ft=3.5)])
    assert best["road:7"]["depth_ft"] == 3.5


def test_merge_best_returns_the_dict_it_filled():
    best = {}
    assert R.merge_best(best, [R.make("structure:1", depth_ft=1.0)]) is best


def test_the_old_inline_loop_would_have_raised():
    """The defect, kept as documentation: the classify tool's loop before 0.9.1."""
    runs = [[_unsampled("structure:1")], [R.make("structure:1", depth_ft=5.0)]]
    best = {}
    raised = None
    try:
        for recs in runs:
            for r in recs:
                if r.get("depth_ft") is not None and (r["id"] not in best or
                                                      r["depth_ft"] > best[r["id"]]["depth_ft"]):
                    best[r["id"]] = r
                best.setdefault(r["id"], r)
    except TypeError as e:
        raised = e
    assert raised is not None
    best = {}
    for recs in runs:
        R.merge_best(best, recs)
    assert best["structure:1"]["depth_ft"] == 5.0
