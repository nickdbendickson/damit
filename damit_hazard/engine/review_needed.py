"""Receptors needing review (0.7.0): structures whose answer rests on something an engineer should look at.

Pure Python. classify fills the inputs (the USA Structures check, the depth sampled on the nearest footprint, the
engineer's review) and this module says which receptors need a look and why:

  footprint_offset        the structure point is not on a building footprint, but a USA Structures footprint lies
                          within OFFSET_SEARCH_M, and the depth sampled on that footprint differs from the point's
                          (wet on one and dry on the other, or by DEPTH_DIFF_FT or more). DWR-8278: a 14.7 m offset
                          between the point and the building flipped the dam from Low to High.
  footprint_offset_class  the same, and scoring those structures on their footprints instead CHANGES THE CLASS
                          (classify re-runs the methods with the footprint depths: alt_runs / mark_class_change).
  address_no_footprint    a wet official address point (911 / NAD) with no building footprint within the USA
                          Structures tolerance: a vacated lot, a pad or a mailbox (Absaraka, 519 and 535 8th St N).
  occupancy_unrecorded    a wet mobile home / campground (or NSI RES2) with no occupancy recorded: a vacated pad
                          or a seasonal site may not count (DWR-8278).

A structure an engineer already ruled on (habitable_review.json: reviewed_habitable or occupancy) is not listed.
Nothing here changes the class: the list is advisory. The engineer rules with damit:reviewhabitable (habitable yes /
no, occupancy, vintage), and the next classify reads that ruling.
"""
from .receptors import copy_receptor

OFFSET_SEARCH_M = 30.0        # footprint looked for around a point that is not on one
DEPTH_DIFF_FT = 1.0           # point vs footprint depth difference worth a look
MAX_LISTED = 500
OCCUPANCY_TYPES = ("mobile_home", "campground")
HYD_KEYS = ("sampled", "depth_ft", "velocity_fps", "dv_ft2s", "dv_source", "dv_same_cell_ft2s", "dv_peak_ft2s",
            "dv_cells_differ", "cells", "wse_ft", "rise_ft", "arrival_h")

MESSAGES = {
    "footprint_offset": "point is {off} m from the nearest building footprint; depth {pd} ft at the point, {fd} ft on "
                        "the footprint",
    "footprint_offset_class": "scoring the offset structures on their footprints changes the class ({now} -> {alt})",
    "address_no_footprint": "wet address point with no building footprint within {tol} m: check imagery for a home",
    "occupancy_unrecorded": "wet {typ} with no occupancy recorded: a vacated pad or seasonal site may not count",
}


def _wet(depth, wet_min):
    return depth is not None and depth > wet_min


def _fmt(v):
    return "?" if v is None else "{:.1f}".format(v)


def reasons(r, wet_min=0.0, usa_tol_m=None):
    """[(code, message)] for one receptor (structures only)."""
    if r.get("kind") != "structure":
        return []
    if r.get("reviewed_habitable") is not None or r.get("review_occupancy"):
        return []                                    # the engineer has ruled
    out = []
    d = r.get("depth_ft")
    alt = r.get("footprint_alt") or None
    if alt is not None:
        fd = alt.get("depth_ft")
        changes_wet = _wet(d, wet_min) != _wet(fd, wet_min)
        big = d is not None and fd is not None and abs(d - fd) >= DEPTH_DIFF_FT
        if changes_wet or big:
            out.append(("footprint_offset", MESSAGES["footprint_offset"].format(
                off=_fmt(r.get("footprint_offset_m")), pd=_fmt(d), fd=_fmt(fd))))
    if r.get("is_911") and _wet(d, wet_min) and r.get("usa_struct_match") == "none":
        out.append(("address_no_footprint", MESSAGES["address_no_footprint"].format(
            tol=_fmt(usa_tol_m) if usa_tol_m is not None else "the")))
    typ = r.get("type") or r.get("suggested_type")
    if typ in OCCUPANCY_TYPES and _wet(d, wet_min) and not r.get("occupancy"):
        out.append(("occupancy_unrecorded", MESSAGES["occupancy_unrecorded"].format(typ=typ.replace("_", " "))))
    return out


def collect(receptors, wet_min=0.0, usa_tol_m=None):
    """[{id, key, type, depth_ft, footprint_depth_ft, footprint_offset_m, usa_struct_match, reasons: [{code,
    message}]}] for the receptors that need a look, wettest first."""
    out = []
    for r in receptors:
        rs = reasons(r, wet_min, usa_tol_m)
        if not rs:
            continue
        alt = r.get("footprint_alt") or {}
        out.append({"id": r["id"], "key": r.get("struct_key") or r["id"], "type": r.get("type") or r.get("suggested_type"),
                    "is_911": bool(r.get("is_911")), "depth_ft": r.get("depth_ft"),
                    "footprint_depth_ft": alt.get("depth_ft"), "footprint_offset_m": r.get("footprint_offset_m"),
                    "usa_struct_match": r.get("usa_struct_match"),
                    "reasons": [{"code": c, "message": m} for c, m in rs]})
    out.sort(key=lambda e: -(e["depth_ft"] or 0.0))
    return out[:MAX_LISTED]


def alt_runs(runs, flagged_ids):
    """Copies of the classify runs with each flagged structure's hydraulics taken from its footprint. Returns
    (runs, n_swapped)."""
    ids = set(flagged_ids)
    out, n = [], 0
    for run in runs:
        recs = []
        for r in run.get("receptors") or []:
            if r.get("id") in ids and r.get("footprint_alt"):
                r2 = copy_receptor(r)
                for k in HYD_KEYS:
                    if k in r2["footprint_alt"]:
                        r2[k] = r2["footprint_alt"][k]
                recs.append(r2)
                n += 1
            else:
                recs.append(copy_receptor(r))
        run2 = dict(run)
        run2["receptors"] = recs
        out.append(run2)
    return out, n


def mark_class_change(needs, now_label, alt_label):
    """Add footprint_offset_class to every footprint_offset entry when the class moved."""
    for e in needs:
        if any(x["code"] == "footprint_offset" for x in e["reasons"]):
            e["reasons"].append({"code": "footprint_offset_class", "message": MESSAGES["footprint_offset_class"].format(
                now=now_label, alt=alt_label)})


def summary(needs):
    """{code: count}."""
    out = {}
    for e in needs:
        for x in e["reasons"]:
            out[x["code"]] = out.get(x["code"], 0) + 1
    return out
