"""DamIT Runner 0.20.0: the reservoir bed for U.S. dams (opt-in; RESERVOIR_BED = bowl | valley).

The bed itself is DamSafety's (core/reservoir_bed.py, core/reservoir_carve.plan_carve: Runner 3.113.0,
ported byte for byte). What differs for a U.S. dam is what the bed is scaled to and where its shoreline
comes from, because DamIT has the NID and not a state stage-storage table:

  target      RESERVOIR_TARGET = max (default): the NID maximum storage at the top of dam, as the breach
              uses it; normal: the NID normal storage below the LiDAR water surface (the pool the LiDAR
              saw is usually near the normal pool). The volume banner says which.
              A stage-storage table the user gives (RESERVOIR_CURVE, CSV elevation_ft, storage_acft) wins:
              the bed is scaled to its storage at the top of dam and reported beside it.
              With no plausible NID storage for the chosen level: the NID surface area x AREA_DEPTH_FACTOR
              x the NID dam height, at the water surface; only without an area or a height, a GLOBathy curve
              for the lake (RESERVOIR_GLOBATHY, CSV with a volume column; its largest volume is the storage
              at the water surface). A GLOBathy curve given beside a usable area x height is a cross-check:
              its volume is written in the note. Implausible = missing, more than area x height, or under
              2 % of it.
  shoreline   the 3DEP hydro-flattened water (the DEM's flat sheet) first; without one, the water masks
              in RESERVOIR_WATER in order (";;"-separated: an NHD waterbody file, then Global Surface
              Water, ...): reservoir_carve.WATER_DEM_FIRST.
  red flags   (the run warnings and the bed record) the storage needs water deeper than the dam height;
              the water the LiDAR shows is more than 30 % off the NID surface area (NID gives it at the
              normal pool); the NID normal storage is above the maximum.
  small dams  under MIN_STORAGE_ACFT (50 ac-ft) the bed is not built: a stock pond's bed does not change
              its breach, and the NID figures for one are often rounded.

AREA_DEPTH_FACTOR 0.30 (0.20.0 had an untuned 0.4) is the median of NID normal storage / (NID surface area x
dam height) over 8,721 U.S. dams matched to a HydroLAKES / GLOBathy lake (2026-11-30): 0.28-0.34 in every size
class; area x 0.30 x height is within 30 % of the NID normal storage for 49 % of them, the GLOBathy volume for 23 %
(about 2x high under 1,000 ac-ft, 0.6x over 10,000), so GLOBathy is the last resort. Lakes under ~10 ha are not
in GLOBathy at all. The 30 % area flag is still an untuned first guess.

DamIT's one-dam run (flood/model.py) puts the breach hydrograph in at the toe of the dam: the reservoir
is not in its model grid, so the bed changes no flood result. It is a storage check: the fitted
elevation-storage curve beside the NID numbers and the DEM as flown, written to the run record
(reservoir_bed) and its depth raster to model/<dam>_carve_depth.tif. A run whose bed misses the storage, or
raises a red flag, says so in its warnings.
"""
import csv
import math
import os

import numpy as np

from .units import FT

BEDS = ("off", "bowl", "valley")
TARGET_MAX, TARGET_NORMAL = "max", "normal"
TARGETS = (TARGET_MAX, TARGET_NORMAL)
TARGET_LABELS = ("NID maximum storage at the top of dam", "NID normal storage below the LiDAR water surface")
MIN_STORAGE_ACFT = 50.0
AREA_DEPTH_FACTOR = 0.30           # median NID normal / (area x height), 8,721 U.S. dams (docstring)
PLAUSIBLE_MIN_FRAC = 0.02          # a storage under 2 % of area x height is not believed
ENV_BED = "DAMIT_RESERVOIR_BED"
ENV_TARGET = "DAMIT_RESERVOIR_TARGET"


def _num(v):
    try:
        x = float(v)
    except (TypeError, ValueError):
        return None
    return x if math.isfinite(x) and x > 0 else None


def normalize_bed(v):
    s = str(v if v is not None else "").strip().lower()
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return BEDS[int(v)] if 0 <= int(v) < len(BEDS) else "off"
    return s if s in BEDS else "off"


def normalize_target(v):
    if isinstance(v, (int, np.integer)) and not isinstance(v, bool):
        return TARGETS[int(v)] if 0 <= int(v) < len(TARGETS) else TARGET_MAX
    s = str(v if v is not None else "").strip().lower()
    return TARGET_NORMAL if s.startswith("normal") else TARGET_MAX


def plausible(storage_acft, area_ac, height_ft):
    """(True, "") or (False, why) for a storage against the lake area and the dam height."""
    v = _num(storage_acft)
    if v is None:
        return False, "not given"
    a, h = _num(area_ac), _num(height_ft)
    if a and h:
        box = a * h
        if v > box:
            return False, "{:,.0f} ac-ft is more than the lake area x the dam height ({:,.0f})".format(v, box)
        if v < PLAUSIBLE_MIN_FRAC * box:
            return False, "{:,.0f} ac-ft is under {:.0%} of the lake area x the dam height ({:,.0f})".format(
                v, PLAUSIBLE_MIN_FRAC, box)
    return True, ""


def _columns(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        rows = list(csv.reader(fh))
    if not rows:
        raise ValueError("{} is empty".format(path))
    head = [c.strip().lower() for c in rows[0]]
    return head, [r for r in rows[1:] if any(c.strip() for c in r)]


def read_curve(path):
    """[[elev_ft, storage_acft], ...] sorted, from a CSV whose header names an elevation column (elev...,
    stage..., wse...) and a storage column (storage..., volume..., acft...)."""
    head, rows = _columns(path)
    ie = next((i for i, h in enumerate(head) if h.startswith(("elev", "stage", "wse", "z"))), None)
    iv = next((i for i, h in enumerate(head) if h.startswith(("stor", "vol", "acft"))), None)
    if ie is None or iv is None:
        raise ValueError("{}: needs an elevation column and a storage column (header {})".format(path, head))
    out = sorted([float(r[ie]), float(r[iv])] for r in rows)
    if len(out) < 2:
        raise ValueError("{}: fewer than two rows".format(path))
    return out


def globathy_volume_acft(path):
    """The largest volume in a GLOBathy h-A-V CSV (column volume_m3 / v_m3, or volume_mcm / v_mcm in million
    m3, or volume_acft), in ac-ft: the lake's storage at its mapped water surface."""
    head, rows = _columns(path)
    for keys, scale in ((("volume_acft", "v_acft"), 1.0),
                        (("volume_mcm", "v_mcm", "vol_mcm"), 1.0e6 / 1233.48184),
                        (("volume_m3", "v_m3", "vol_m3", "volume", "v"), 1.0 / 1233.48184)):
        i = next((k for k, h in enumerate(head) if h in keys), None)
        if i is not None:
            v = max(float(r[i]) for r in rows if r[i].strip())
            return v * scale
    raise ValueError("{}: no volume column (volume_m3, volume_mcm or volume_acft)".format(path))


def resolve_target(p, notes=None):
    """The bed's target (reservoir_carve.plan_carve `target`) from the run inputs: RESERVOIR_TARGET, the NID
    normal / maximum storage, NID surface area and height, RESERVOIR_CURVE, RESERVOIR_GLOBATHY."""
    notes = [] if notes is None else notes
    choice = normalize_target(p.get("reservoir_target"))
    vmax = _num(p.get("max_storage_acft")) or _num(p.get("storage_acft"))
    vnorm = _num(p.get("normal_storage_acft"))
    area = _num(p.get("nid_area_ac")) or _num(p.get("area_ac"))
    h = _num(p.get("height_ft"))
    base = {"normal_acft": vnorm, "max_acft": vmax, "area_ac": area, "area_at": "water",
            "height_ft": h, "choice": choice}
    if p.get("reservoir_curve"):
        curve = read_curve(p["reservoir_curve"])
        top = _num(p.get("top_ft"))
        es, vs = [c[0] for c in curve], [c[1] for c in curve]
        v = float(np.interp(top, es, vs)) if top else vs[-1]
        if top and top > es[-1]:
            notes.append("the stage-storage table ends at {:.2f} ft, below the top of dam {:.2f} ft: its last "
                         "storage was used".format(es[-1], top))
        return dict(base, acft=v, at="top", curve=curve,
                    source="the stage-storage table {}".format(os.path.basename(str(p["reservoir_curve"]))))
    want, at, label = ((vnorm, "water", "NID normal storage") if choice == TARGET_NORMAL
                       else (vmax, "top", "NID maximum storage"))
    # NID's surface area is at the normal pool: against it, the normal storage is the depth over the area;
    # the maximum storage holds more than area x height when the pool spreads above the normal pool, so the
    # box test uses the normal pool's figures only
    ok, why = plausible(want, area, h) if choice == TARGET_NORMAL else (bool(_num(want)), "not given")
    if ok:
        return dict(base, acft=want, at=at, source=label)
    notes.append("{} {}; ".format(label, why))
    gv, gerr = None, None
    if p.get("reservoir_globathy"):
        try:
            gv = globathy_volume_acft(p["reservoir_globathy"])
        except (OSError, ValueError) as e:
            gerr = str(e)
    if area and h:
        v = area * AREA_DEPTH_FACTOR * h
        notes[-1] += "the lake area x {:g} x the dam height ({:,.0f} ac-ft) below the water surface was used " \
                     "(median ratio for U.S. dams; half are within 30 %)".format(AREA_DEPTH_FACTOR, v)
        if gv is not None:
            notes[-1] += "; the GLOBathy curve gives {:,.0f} ac-ft ({:.2f}x), a cross-check only".format(gv, gv / v)
        return dict(base, acft=v, at="water", globathy_acft=gv,
                    source="lake area x {:g} x dam height".format(AREA_DEPTH_FACTOR))
    if gv is not None:
        notes[-1] += "no NID surface area or height; the GLOBathy curve's {:,.0f} ac-ft below the water surface " \
                     "was used".format(gv)
        return dict(base, acft=gv, at="water", source="the GLOBathy curve {}".format(
            os.path.basename(str(p["reservoir_globathy"]))))
    if gerr:
        notes[-1] += "the GLOBathy curve was not read ({}); ".format(gerr)
    notes[-1] += "no storage to scale the bed to"
    return None


def check(p, wkt, s, model_dir, log=print):
    """The bed for one DamIT run (flood/model.py, after site()): None when RESERVOIR_BED is off, else the record
    (reservoir_carve's report plus the target and why), with 'warnings' for the run. Never raises."""
    bed = normalize_bed(p.get("reservoir_bed") or os.environ.get(ENV_BED))
    if bed == "off":
        return None
    out = {"bed": bed, "applied": False, "warnings": []}
    try:
        vmax = _num(p.get("max_storage_acft")) or _num(p.get("storage_acft"))
        if vmax is not None and vmax < MIN_STORAGE_ACFT and not p.get("reservoir_curve"):
            out["why"] = "storage {:,.0f} ac-ft is under {:g} ac-ft: no bed is built for a small pond".format(
                vmax, MIN_STORAGE_ACFT)
            log("Reservoir bed: " + out["why"])
            return out
        notes = []
        if p.get("reservoir_target") in (None, "") and os.environ.get(ENV_TARGET):
            p = dict(p, reservoir_target=os.environ.get(ENV_TARGET))
        tgt = resolve_target(p, notes)
        out["target_notes"] = notes
        for n in notes:
            out["warnings"].append("Reservoir bed: " + n + ".")
        if tgt is None:
            out["why"] = "no storage to scale the bed to"
            return out
        from ..core import breach as CB
        from ..core import reservoir_carve as rc
        from ..core.grid import Grid as CoreGrid
        from . import rasters as R
        dam = CB.DamData(dam_id=str(p["dam_id"]), dam_height_ft=float(p["height_ft"]),
                         storage_top_acft=float(vmax or tgt["acft"]), top_of_dam_ft=float(p["top_ft"]),
                         surface_area_top_ac=None, breach_bottom_ft=_num(p.get("bottom_ft")),
                         crest_width_ft=_num(p.get("crest_width")), us_slope_h=_num(p.get("us_slope")))
        # the pool's reach: as the Runner (3 x the root of an area; the NID area at the normal pool is small,
        # so the maximum storage over the height is the area used here), 600 m to 5 km
        area_m2 = (float(vmax or tgt["acft"]) * 1233.48184) / max(float(p["height_ft"]) * FT * 0.5, 0.3)
        rad = min(max(3.0 * math.sqrt(area_m2), rc.RADIUS_MIN_M), rc.RADIUS_MAX_M)
        cell = rc.carve_cell(rad)
        x, y = s["dam_xy"]
        b = (x - rad - 2 * cell, y - rad - 2 * cell, x + rad + 2 * cell, y + rad + 2 * cell)
        fg = R.read_window(p["dem"], b, cell, wkt, p.get("z_units"))
        g = CoreGrid(fg.data, fg.x0, fg.y0, fg.dx, crs_wkt=wkt)
        wmask, wsrc, wnote = rc.water_mask_on(g, p.get("reservoir_water"), wkt, environ={})
        if wnote:
            log(wnote)
        line = s.get("line")
        res = rc.plan_carve(g, dam, s["dam_xy"], s["downstream"], rc.MODE_ON,
                            crest_line=[tuple(map(float, q)) for q in line] if line is not None else None,
                            radius_m=rad, method=bed, water_mask=wmask, water_source=wsrc, target=tgt,
                            water_order=rc.WATER_DEM_FIRST)
        rep = res["report"]
        out.update(rep)
        out["bed"] = bed
        out["target_choice"] = tgt.get("choice")
        out["hydraulics"] = ("not used by the flood model: DamIT's one-dam run puts the breach hydrograph in at "
                             "the toe, so the reservoir is not in its grid; this is a storage check")
        if res["applied"]:
            name = rc.safe_name(p.get("dam_id"))
            os.makedirs(model_dir, exist_ok=True)
            pth = rc.write_tif(res["depth"], os.path.join(model_dir, name + "_carve_depth.tif"), wkt)
            if pth:
                out["files"] = {"depth": os.path.relpath(pth, os.path.dirname(model_dir))}
            tg = rep.get("target") or {}
            log("Reservoir bed ({}): scaled to {} {:,.1f} ac-ft {}; {:+.1f}% after.".format(
                bed, tg.get("source"), tg.get("acft") or 0.0,
                "below the water surface" if tg.get("at") == "water" else "at the top of dam",
                (rep.get("after") or {}).get("volume_error_pct") or 0.0))
            for f in rep.get("red_flags") or ():
                out["warnings"].append("Reservoir bed: CHECK: " + f + ".")
        else:
            out["warnings"].append("Reservoir bed ({}) not built: {}.".format(bed, rep.get("why")))
        out.pop("note", None)
    except Exception as e:                                       # noqa: BLE001 - a check, never the run
        out["why"] = "failed: {}: {}".format(type(e).__name__, e)
        out["warnings"].append("Reservoir bed check failed ({}); the run is unchanged.".format(out["why"]))
    for w in out["warnings"]:
        log(w)
    return out


def banner_lines(rec):
    """Markdown for a DamIT report: the target (NID normal or maximum, or the user's table), the red flags
    and the fitted curve beside it (core/run_health.reservoir_lines on the same record)."""
    from ..core import run_health
    if not rec or not rec.get("applied"):
        return []
    tg = rec.get("target") or {}
    head = ["**Reservoir storage: the bed is scaled to {} ({:,.1f} ac-ft {}).**".format(
        tg.get("source") or "the storage", tg.get("acft") or 0.0,
        "below the LiDAR water surface" if tg.get("at") == "water" else "at the top of dam"), ""]
    return head + run_health.reservoir_lines({"reservoir_carve": rec})

