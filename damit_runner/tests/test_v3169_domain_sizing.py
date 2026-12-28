"""DamIT port of the pure arithmetic in DamSafety Runner tests/test_v3169.py (Runner 3.169.0).

The first domain is sized from the breach volume, carried on past the trace, and a flagged edge
moves in proportion to the volume that left through it. End-to-end runs and the ND offline-pack
dam line are not ported here: DamIT has no dwr_lines pack, and a crest still comes from DAM_LINES.
"""
import numpy as np

from damit_runner.compat import midcrest as mc
from damit_runner.core import domain_sizing as D
from damit_runner.core import lisflood
from damit_runner.core.units import ACFT, MILE
from damit_runner.tests._dwr_registry import test

ABSARAKA_ACFT = 1612.59


class _St(object):
    def __init__(self, **kw):
        self.initial_length_mi, self.half_width_mi, self.max_extent_mi = 4.0, 1.0, 40.0
        self.initial_length_auto = self.half_width_auto = False
        self.first_domain_depth_ft = D.DEPTH_FT
        self.__dict__.update(kw)


@test
def v3169_first_domain_from_the_breach_volume_absaraka():
    r = D.first_domain(ABSARAKA_ACFT * ACFT, max_extent_mi=40.0)
    assert abs(r["area_ac"] - 4031.5) < 1.0, r
    assert abs(r["reach_mi"] - 25.1) < 0.1, r
    assert abs(r["length_mi"] - 45.2) < 0.1 and abs(r["half_width_mi"] - 7.7) < 0.05, r
    assert not r["capped"] and "1,613 ac-ft" in r["basis"] and "0.4 ft" in r["basis"], r
    assert 16.0 < r["length_mi"] < 48.0 and 6.1 < r["half_width_mi"] < 8.0
    assert D.first_domain(ABSARAKA_ACFT * ACFT, max_extent_mi=40.0) == r


@test
def v3169_first_domain_floors_grows_with_volume_and_is_held_to_the_cap():
    tiny = D.first_domain(7.0 * ACFT, max_extent_mi=20.0)
    assert tiny["length_mi"] == 4.0 and tiny["half_width_mi"] == 1.0, tiny
    assert D.first_domain(0.0)["length_mi"] == 4.0 and D.first_domain(None)["length_mi"] == 4.0
    prev = 0.0
    for v in (50.0, 100.0, 375.0, 756.0):
        r = D.first_domain(v * ACFT)
        assert r["length_mi"] > prev and r["half_width_mi"] >= 1.0, (v, r)
        prev = r["length_mi"]
    assert (D.first_domain(375 * ACFT, depth_ft=0.2)["length_mi"]
            > D.first_domain(375 * ACFT, depth_ft=0.4)["length_mi"]
            > D.first_domain(375 * ACFT, depth_ft=1.0)["length_mi"])
    big = D.first_domain(ABSARAKA_ACFT * ACFT, max_extent_mi=20.0)
    assert big["capped"] and big["length_mi"] == 25.0 and big["half_width_mi"] == 6.0, big
    assert "held to the largest domain" in big["basis"]


@test
def v3169_a_size_the_user_gave_is_never_replaced():
    v = ABSARAKA_ACFT * ACFT
    L, W, info = D.resolve_first_domain(_St(initial_length_mi=16.0, half_width_mi=6.1), v)
    assert (L, W, info) == (16.0, 6.1, None)
    L, W, info = D.resolve_first_domain(
        _St(initial_length_mi=48.0, half_width_mi=8.0, half_width_auto=True), v)
    assert L == 48.0 and abs(W - 7.7) < 0.05 and info["length_from"] == "setting" \
        and info["half_width_from"] == "estimate", (L, W, info)
    L, W, info = D.resolve_first_domain(_St(initial_length_auto=True, half_width_mi=8.0), v)
    assert abs(L - 45.2) < 0.1 and W == 8.0 and info["half_width_from"] == "setting"
    L, W, info = D.resolve_first_domain(_St(initial_length_auto=True, half_width_auto=True), v)
    assert abs(L - 45.2) < 0.1 and abs(W - 7.7) < 0.05 and info["used_length_mi"] == L
    from damit_runner.core import workflow
    s = workflow.RunSettings()
    assert s.initial_length_auto is False and s.half_width_auto is False
    assert s.proportional_growth is True
    assert s.breach_site == "main"


@test
def v3169_cap_bounds_holds_the_dam_and_the_trace_and_leaves_small_domains_alone():
    cap = 40.0 * MILE
    cs = 10.0
    dam, inflow = (622352.0, 5204572.0), (622485.0, 5204660.0)
    path = [(622485.0 + t * 70000.0, 5204660.0 - t * 12000.0 - 4000.0 * np.sin(6 * t))
            for t in np.linspace(0, 1, 400)]
    xs = [p[0] for p in path]
    ys = [p[1] for p in path]
    W = 8.0 * MILE
    b0 = (min(xs) - W, min(ys + [dam[1]]) - W, max(xs) + W, max(ys + [dam[1]]) + W)
    b0 = tuple(np.floor(np.array(b0) / cs) * cs)
    assert (b0[2] - b0[0]) > cap, "the test domain must be over the cap"
    b, cut = D.cap_bounds(b0, cap, [dam, inflow], path, cs, 0.05 * cap)
    assert cut == ["E-W"], cut
    assert b[2] - b[0] <= cap + 1e-6 and b[2] - b[0] >= cap - cs - 1e-6, b[2] - b[0]
    assert b[1] == b0[1] and b[3] == b0[3]
    assert b[0] <= dam[0] - 0.05 * cap + 1e-6, "the dam keeps its margin on the upstream side"
    assert b[0] >= b0[0] and b[2] <= b0[2], "a window inside the original domain"
    assert (b[0] - b0[0]) % cs == 0, "on the cell lattice"
    inside = sum(1 for x in xs if b[0] <= x <= b[2])
    assert inside >= 0.7 * len(xs), inside
    b2, cut2 = D.cap_bounds((0.0, 0.0, 100000.0, 90000.0), 50000.0, [(10000.0, 5000.0)],
                            [(10000.0 + i * 500.0, 5000.0 + i * 400.0) for i in range(100)], 10.0,
                            1000.0)
    assert cut2 == ["E-W", "N-S"] and b2[2] - b2[0] == 50000.0 and b2[3] - b2[1] == 50000.0, b2
    assert b2[0] <= 9000.0 and b2[1] <= 4000.0, b2
    assert D.cap_bounds(b0, 100.0 * MILE, [dam], path, cs, 0.0) == (tuple(map(float, b0)), [])
    assert D.cap_bounds(b0, 0, [dam], path, cs, 0.0)[1] == []
    assert D.cap_bounds(b0, None, [dam], path, cs, 0.0)[1] == []
    assert D.cap_bounds(b0, cap, [dam, inflow], path, cs, 0.05 * cap) == (b, cut)


@test
def v3169_the_tail_is_left_out_where_there_is_no_flow_direction():
    from damit_runner.core import terrain
    cs = 10.0
    W = 3.0 * MILE
    path = [(float(x), 0.0) for x in range(0, 8000, 100)]
    _b, info = D.first_bounds(path, (0.0, 0.0), W, 40000.0, 7900.0, cs)
    assert info["tail_mi"] == 0.0 and info["tail_end"] is None and info["tail_points"] == []
    assert info["heading"] is None
    assert D.trace_tail([(0.0, 0.0)], 0.0, 1000.0) == ([], None)
    assert D.trace_tail(path, 7900.0, 0.0) == ([], None)
    assert D.trace_tail(path, 7900.0, 8000.0, tail_fraction=0.0) == ([], None)
    tail, h = D.trace_tail(path, 7900.0, 8000.0)
    assert abs(h[0] - 1.0) < 1e-9 and abs(h[1]) < 1e-9, h
    assert abs(tail[-1][0] - (7900.0 + 2000.0)) < 1e-6 and abs(tail[-1][1]) < 1e-9, tail[-1]
    _b, info = D.first_bounds(path, (0.0, 0.0), W, 8000.0, 7900.0, cs)
    assert info["upstream_sides"] == ["W"]
    sw = [(-float(t), -float(t)) for t in range(0, 8000, 100)]
    _b2, info2 = D.first_bounds(sw, (0.0, 0.0), W, 11000.0, 11000.0, cs)
    assert sorted(info2["upstream_sides"]) == ["E", "N"], info2
    ne = [(0.5 * t, 0.866 * t) for t in range(0, 8000, 100)]
    _b3, info3 = D.first_bounds(ne, (0.0, 0.0), W, 8000.0, 8000.0, cs)
    assert sorted(info3["upstream_sides"]) == ["S", "W"], info3
    bq, iq = D.first_bounds(path, (0.0, 0.0), W, 8000.0, 7900.0, cs, tail_fraction=0.0,
                            upstream_fraction=1.0)
    assert bq == terrain.path_bounds(path + [(0.0, 0.0)], W, snap=cs) and iq["upstream_sides"] == []


_DOMAIN_KEYS = ("initial_length_auto", "half_width_auto", "first_domain_depth_ft",
                "proportional_growth", "expand_max_step_factor")


@test
def v3169_new_settings_stay_out_of_the_run_key_at_their_defaults():
    from damit_runner.core import workflow
    st = workflow.RunSettings()
    assert all(k in st.as_dict() for k in _DOMAIN_KEYS), "the report still lists them"
    assert "breach_site" not in workflow.RunSettings(breach_site="midcrest").as_dict()
    assert st.as_dict()["breach_site"] == "main"
    key = workflow.key_settings(st)
    assert not [k for k in _DOMAIN_KEYS if k in key], key
    old = workflow.RunSettings()
    for k in _DOMAIN_KEYS:
        delattr(old, k)
    assert not [k for k in _DOMAIN_KEYS if k in old.as_dict()]
    assert workflow.key_settings(old) == key
    assert workflow._hash(workflow.run_key_parts(None, (0.0, 0.0), old, {}, None)) == \
        workflow._hash(workflow.run_key_parts(None, (0.0, 0.0), st, {}, None))
    base = workflow._hash(workflow.run_key_parts(None, (0.0, 0.0), st, {}, None))
    for k, v in (("initial_length_auto", True), ("half_width_auto", True),
                 ("first_domain_depth_ft", 0.8), ("proportional_growth", False),
                 ("expand_max_step_factor", 3.0), ("breach_site", "toe")):
        s2 = workflow.RunSettings(**{k: v})
        assert k in workflow.key_settings(s2), k
        assert workflow._hash(workflow.run_key_parts(None, (0.0, 0.0), s2, {}, None)) != base, k


@test
def v3169_growth_mi_is_the_distance_the_edge_moved_after_the_cap():
    mi = MILE
    b = (0.0, 0.0, 20.0 * mi, 10.0 * mi)
    steps = {"E": 9.8 * mi, "N": 1.0 * mi}
    nb, capped, _moved = D.grow_bounds(b, steps, 26.0 * mi, 10.0)
    got = D.applied_steps(b, nb, steps)
    assert capped and set(got) == {"E", "N"}
    assert abs(got["E"] - (nb[2] - b[2])) < 1e-9 and got["E"] < 6.1 * mi, got
    assert abs(got["N"] - 1.0 * mi) < 1e-9, got
    assert steps == {"E": 9.8 * mi, "N": 1.0 * mi}
    nb2, _c, _m = D.grow_bounds(b, {"W": 2.0 * mi, "S": 1.0 * mi}, None, 10.0)
    assert D.applied_steps(b, nb2, {"W": 2.0 * mi, "S": 1.0 * mi}) == {"W": 2.0 * mi, "S": 1.0 * mi}
    full = (0.0, 0.0, 26.0 * mi, 10.0 * mi)
    nb3, _c, moved3 = D.grow_bounds(full, {"E": 3.0 * mi}, 26.0 * mi, 10.0)
    assert not moved3 and D.applied_steps(full, nb3, {"E": 3.0 * mi}) == {"E": 0.0}


def _seg_dist(x, y, a, b):
    vx, vy = b[0] - a[0], b[1] - a[1]
    t = max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / (vx * vx + vy * vy)))
    return float(np.hypot(a[0] + t * vx - x, a[1] + t * vy - y))


def _near(xy, want, tol):
    return float(np.hypot(xy[0] - want[0], xy[1] - want[1])) <= tol


@test
def v3169_foot_station_and_toe_site_on_a_dam_line():
    line = [(0.0, 0.0), (100.0, 100.0), (100.0, 300.0)]
    assert abs(mc.foot_station(line, (60.0, 40.0)) - np.hypot(50, 50)) < 1e-6
    assert abs(mc.foot_station(line, (130.0, 200.0)) - (np.hypot(100, 100) + 100.0)) < 1e-6
    assert mc.foot_station([(0.0, 0.0)], (1.0, 1.0)) is None
    assert mc.toe_site([(0.0, 0.0)], lambda x, y: 1.0, (1.0, 1.0)) is None
    assert mc.highest_site([(0.0, 0.0)], lambda x, y: 1.0) is None

    def z(x, y):
        d = min(_seg_dist(x, y, a, b) for a, b in zip(line[:-1], line[1:]))
        return 100.0 + max(0.0, 3.0 - 0.5 * d) + (0.5 if y < 70.0 else 0.0)
    mid = mc.midcrest(line, z)
    assert mid["xy"][0] > 99.0 and mid["xy"][1] > 110.0, mid
    rec = mc.toe_site(line, z, (80.0, 40.0))
    assert rec["site"] == "toe" and not rec["at_edge"] and "maximum section" in rec["note"], rec
    assert _near(rec["xy"], (60.0, 60.0), 1.0) and abs(rec["z_m"] - 103.5) < 1e-6, rec
    assert abs(rec["station_m"] - 84.9) < 0.2
    assert mc.summary_line(rec).startswith("Dam point: breach at the maximum section"), \
        mc.summary_line(rec)
    hi = mc.highest_site(line, z)
    assert hi["site"] == "highest" and hi["xy"][1] < 70.5 and abs(hi["z_m"] - 103.5) < 1e-6, hi
    assert "highest crest on the dam line" in hi["note"]


@test
def v3168_boann_fast_label_is_not_called_lisfloods_acc_scheme():
    for t in (lisflood.engine_label(lisflood.GPU_EXE), lisflood.describe_exe(lisflood.GPU_EXE)):
        assert "NOT LISFLOOD-FP" in t and "8.3's ACC" not in t and t.startswith("Boann, fast"), t


from damit_runner.tests._dwr_registry import make_case  # noqa: E402

DamSafetyTests = make_case(__name__)
