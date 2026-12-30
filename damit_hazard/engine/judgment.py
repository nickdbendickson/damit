"""Advisory "the class rests on ..." checks. The class is not changed.

Each check re-runs classify() so the comparison is final class against final class: a
sole-access road (M8b) or a lifeline (M11a) that holds the class still holds it without the
lone 911 points, or on another velocity basis. DamIT has no DamSafety extra_criteria raise;
those catalog methods are the DamIT equivalent (DWR_Plugins PR #807).
"""
from . import core
from . import tm11 as TM
from .receptors import copy_receptor

VEL_KEY_P95 = "p95"
VEL_KEY_DEPTH = "depth"


def _copy_runs(runs):
    out = []
    for run in runs:
        r = dict(run)
        r["receptors"] = [copy_receptor(x) for x in (run.get("receptors") or [])]
        out.append(r)
    return out


def _classify(cat, cfg, runs, dam, charts, habitable_rule):
    return core.classify(cat, cfg, runs, dam=dict(dam or {}), charts=charts,
                         habitable_rule=habitable_rule)


def _drops(as_run, alt, final):
    """True when the final class rests on what `alt` leaves out."""
    return as_run == final and alt < as_run


def lone_911(r):
    """A 911 address point counted as a structure of its own (no building).

    usa_struct_match == "none" is not enough: a structure-layer building tagged as its
    911 point can miss the USA Structures layer and still be a building.
    """
    if r.get("kind") != "structure" or not r.get("is_911"):
        return False
    if r.get("reviewed_habitable") is False:
        return False
    return bool(r.get("lone_address") or str(r.get("id") or "").startswith("address_point:"))


def _lone_counted(recs, habitable_rule, habitable_types):
    out = []
    for r in recs:
        if not lone_911(r):
            continue
        if habitable_rule == core.RULE_REVIEWED:
            if core.reviewed_status(r, habitable_types)[0] != core.STATUS_YES:
                continue
        elif not core.habitable_basis(r, habitable_types)[0]:
            continue
        out.append(r)
    return out


def _all_recs(runs):
    seen, out = set(), []
    for run in runs:
        for r in run.get("receptors") or []:
            if r["id"] not in seen:
                seen.add(r["id"])
                out.append(r)
    return out


def _without(runs, ids):
    ids = set(ids)
    out = _copy_runs(runs)
    for run in out:
        run["receptors"] = [r for r in run["receptors"] if r["id"] not in ids]
    return out


def _label(cfg, cls):
    return (cfg.get("labels") or {}).get(cls, core.C.GENERIC_LABELS.get(cls, str(cls)))


def lone_point_judgment(result, cat, cfg, runs, dam=None, charts=None,
                        habitable_rule=core.RULE_LEGACY):
    """When the class rests on 911 address points with no building, say so. Compares final
    classes. When a dry cut-off 911 point shares the hinge, the message names it too."""
    recs = _all_recs(runs)
    types = cat.get("habitable_types") or []
    lone = _lone_counted(recs, habitable_rule, types)
    if not lone:
        return ""
    ids = {r["id"] for r in lone}
    as_run = _classify(cat, cfg, _copy_runs(runs), dam, charts, habitable_rule)
    without = _classify(cat, cfg, _without(runs, ids), dam, charts, habitable_rule)
    final = result["suggested_class"]
    rests = _drops(as_run["suggested_class"], without["suggested_class"], final)
    cut = [r for r in recs if lone_911(r) and (r.get("cut_off") or r.get("isolated"))
           and not ((r.get("depth_ft") or 0) > float(cfg["general"].get("wet_min_depth_ft", 0.0)))]
    if cut and not rests:
        ids.update(r["id"] for r in cut)
        without = _classify(cat, cfg, _without(runs, ids), dam, charts, habitable_rule)
        if _drops(as_run["suggested_class"], without["suggested_class"], final):
            rests, lone = True, lone + [r for r in cut if r["id"] not in {x["id"] for x in lone}]
    if not rests:
        return ""
    names = []
    wet_min = float(cfg["general"].get("wet_min_depth_ft", 0.0))
    for r in lone[:4]:
        if (r.get("depth_ft") or 0) > wet_min:
            names.append("{} ({:.1f} ft)".format(r["id"], r.get("depth_ft") or 0.0))
        else:
            names.append("{} (dry, loses all mapped road access)".format(r["id"]))
    more = "" if len(lone) <= 4 else " and {} more".format(len(lone) - 4)
    msg = ("The class rests on {} 911 address point(s) with no building: {} (without them {}) "
           "- {}{}; confirm on imagery that these are dwellings. The class is not changed."
           .format(len(lone), result["suggested_label"], without["suggested_label"],
                   "; ".join(names), more))
    return msg


def _p95(values):
    xs = sorted(v for v in values if v is not None)
    if not xs:
        return None
    i = int(round(0.95 * (len(xs) - 1)))
    return xs[i]


def _zone_at(charts, rec, velocity, cat):
    mapping = ((cat.get("methods") or {}).get("M1") or {}).get("params", {}).get("chart_for_type") or {}
    key = rec.get("type") or "home"
    raw = mapping.get(key) or mapping.get("home") or ["houses"]
    if isinstance(raw, str):
        raw = [raw]
    cids = [c for c in raw if charts.digitized(c)]
    d = rec.get("depth_ft") or 0.0
    if d <= 0 or velocity is None or not cids:
        return TM.LOW
    best = TM.LOW
    for cid in cids:
        z = charts.zone(cid, d, velocity)
        if TM.RANK[z] > TM.RANK[best]:
            best = z
    return best


def _alt_velocity(rec, basis):
    cells = rec.get("cells") or []
    vels = [c[1] for c in cells if c and c[0] and c[0] > 0 and c[1] is not None]
    if basis == VEL_KEY_DEPTH:
        return 0.0
    if vels:
        return _p95(vels)
    return rec.get("velocity_fps")


def _with_velocity(runs, ids, basis):
    out = _copy_runs(runs)
    for run in out:
        for r in run["receptors"]:
            if r["id"] not in ids:
                continue
            v = _alt_velocity(r, basis)
            r["velocity_fps"] = v
            if r.get("cells"):
                r["cells"] = [(c[0], v if (c[0] or 0) > 0 else c[1]) for c in r["cells"]]
            d = r.get("depth_ft") or 0.0
            r["dv_peak_ft2s"] = d * (v or 0.0)
            # Keep a supplied DV raster. Same-cell DV is recomputed from the cells; peak
            # depth x alternate velocity is not the product the class used.
            if r.get("dv_source") == "raster":
                continue
            if r.get("cells"):
                wet = [(c[0], c[1]) for c in r["cells"]
                       if c and (c[0] or 0) > 0 and c[1] is not None]
                same = max((a * b for a, b in wet), default=0.0)
                r["dv_same_cell_ft2s"] = same
                r["dv_ft2s"] = same
                r["dv_source"] = r.get("dv_source") or "cells"
            elif r.get("dv_ft2s") is None:
                r["dv_ft2s"] = d * (v or 0.0)
                r["dv_same_cell_ft2s"] = r["dv_ft2s"]
    return out


def velocity_hinge_judgment(result, cat, cfg, runs, dam=None, charts=None,
                            habitable_rule=core.RULE_LEGACY):
    """Does the class rest on peak velocity? Reclassify with the 95th-percentile velocity of
    each hinging structure's cells, and with depth alone. Final classes."""
    charts = charts or TM.load()
    recs = [r for r in _all_recs(runs) if r.get("kind") == "structure"]
    hinge = []
    for r in recs:
        peak = r.get("velocity_fps")
        if peak is None or (r.get("depth_ft") or 0) <= 0:
            continue
        z_peak = _zone_at(charts, r, peak, cat)
        z_p95 = _zone_at(charts, r, _alt_velocity(r, VEL_KEY_P95), cat)
        z_dep = _zone_at(charts, r, 0.0, cat)
        if TM.RANK[z_peak] > TM.RANK[z_p95] or TM.RANK[z_peak] > TM.RANK[z_dep]:
            hinge.append(r)
    result["velocity_hinge"] = {"structures": len(hinge), "ids": [r["id"] for r in hinge],
                                "rests": False, VEL_KEY_P95: None, VEL_KEY_DEPTH: None}
    if not hinge:
        return ""
    ids = {r["id"] for r in hinge}
    as_run = _classify(cat, cfg, _copy_runs(runs), dam, charts, habitable_rule)
    what = []
    out = result["velocity_hinge"]
    labels = {VEL_KEY_P95: "the 95th-percentile velocity of each structure's cells",
              VEL_KEY_DEPTH: "depth alone (velocity 0)"}
    for key in (VEL_KEY_P95, VEL_KEY_DEPTH):
        alt = _classify(cat, cfg, _with_velocity(runs, ids, key), dam, charts, habitable_rule)
        lower = _drops(as_run["suggested_class"], alt["suggested_class"], result["suggested_class"])
        out[key] = {"class": alt["suggested_class"], "label": alt["suggested_label"],
                    "lower": bool(lower)}
        if lower:
            what.append("with {}: {}".format(labels[key], alt["suggested_label"]))
    names = "; ".join(
        "{} ({:.1f} ft deep, peak {:.1f} ft/s)".format(
            r["id"], r.get("depth_ft") or 0.0, r.get("velocity_fps") or 0.0) for r in hinge[:6])
    if what:
        out["rests"] = True
        msg = ("The class rests on velocity: {} as run (peak velocity at each structure); {}. "
               "{} structure(s) are in a more severe zone only because of velocity: {}. "
               "The class is not changed.".format(
                   result["suggested_label"], "; ".join(what), len(hinge), names))
    else:
        msg = ("{} structure(s) are in a more severe zone only because of velocity ({}); the "
               "class is the same with the 95th-percentile velocity of their cells and on "
               "depth alone.".format(len(hinge), names))
    out["text"] = msg
    return msg


def _no_footprint_911(recs):
    """Wet 911 points with no building footprint (DamIT's USA Structures 'none')."""
    return [r for r in recs if r.get("kind") == "structure" and r.get("is_911")
            and r.get("usa_struct_match") == "none" and (r.get("depth_ft") or 0) > 0]


def ms_rule_judgment(result, cat, cfg, runs, dam=None, charts=None,
                     habitable_rule=core.RULE_LEGACY):
    """DamIT has no 300 ft Microsoft drop. The equivalent check: 911 points with no USA
    Structures footprint. Counted or not, the message compares final classes."""
    recs = _all_recs(runs)
    pts = _no_footprint_911(recs)
    if not pts:
        return ""
    types = cat.get("habitable_types") or []
    counted = []
    for r in pts:
        if habitable_rule == core.RULE_REVIEWED:
            if core.reviewed_status(r, types)[0] == core.STATUS_YES:
                counted.append(r)
        elif core.habitable_basis(r, types)[0]:
            counted.append(r)
    as_run = _classify(cat, cfg, _copy_runs(runs), dam, charts, habitable_rule)
    if counted:
        alt = _classify(cat, cfg, _without(runs, {r["id"] for r in counted}), dam, charts,
                        habitable_rule)
        msg = ("{} 911 address point(s) with no building footprint are counted. Without them "
               "the class would be {}; now {}. The class is not changed.".format(
                   len(counted), alt["suggested_label"], result["suggested_label"]))
        if alt["suggested_class"] == result["suggested_class"] == as_run["suggested_class"]:
            msg = ("{} 911 address point(s) with no building footprint are counted; the class "
                   "is the same without them ({}).".format(
                       len(counted), result["suggested_label"]))
        return msg
    # not counted under the reviewed rule: what counting them would give
    extra_runs = _copy_runs(runs)
    ids = {r["id"] for r in pts}
    for run in extra_runs:
        for r in run["receptors"]:
            if r["id"] in ids:
                r["reviewed_habitable"] = True
                r["habitable"] = True
    alt = _classify(cat, cfg, extra_runs, dam, charts, habitable_rule)
    return ("{} wet 911 address point(s) with no building footprint are not counted. Counted, "
            "they would give {}; now {}. The class is not changed.".format(
                len(pts), alt["suggested_label"], result["suggested_label"]))


def apply(result, cat, cfg, runs, dam=None, charts=None, habitable_rule=core.RULE_LEGACY):
    """Run the three checks and store their messages on the result. Never changes the class."""
    items = []
    for fn in (lone_point_judgment, velocity_hinge_judgment, ms_rule_judgment):
        try:
            msg = fn(result, cat, cfg, runs, dam=dam, charts=charts,
                     habitable_rule=habitable_rule)
        except Exception as e:                       # noqa - advisory; never fails the run
            msg = "{} skipped: {}: {}".format(fn.__name__, type(e).__name__, e)
        if msg:
            items.append({"check": fn.__name__, "message": msg})
    result["judgment"] = items
    return items
