"""Write the dam folder the DamIT plugins read. Does not start QGIS.

<work>/dams/<id>/dam.json is a "damit/dam_record". A folder first written by the North Dakota suite
("nd_dam_suite/dam_record", same layout) is merged the same way and keeps its format string, so an existing ND
work folder can be reused as an example. Any other file is left untouched."""

from __future__ import annotations

import json
import math
import os
import re
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from damit_desktop.hazard_class import class_ordinal
from damit_desktop.nid_rule import NID_ID_RE, OTHER_INVENTORY_RE, is_nid_id, nid_rule  # noqa: F401 (DamIT Catalog's rule)

# One lock per dam folder. The desktop server runs one thread per request, so two jobs on the same dam would both
# read dam.json, merge, and write — the second clobbering the first (a lost field or status entry). Serialise the
# read-merge-write per folder. Keyed by resolved path; the set stays tiny (a handful of dams per session).
_folder_locks: dict[str, threading.Lock] = {}
_folder_locks_guard = threading.Lock()


def _folder_lock(folder: Path) -> threading.Lock:
    key = str(folder)
    with _folder_locks_guard:
        lock = _folder_locks.get(key)
        if lock is None:
            lock = threading.Lock()
            _folder_locks[key] = lock
        return lock

PHRASE = "proposed — embankment inserted from the drawn line"
FT = 0.3048
FORMAT = "damit/dam_record"
#: Formats merged in place (same fields/sources/status layout). The ND suite's is accepted so ND example folders work.
ACCEPTED_FORMATS = (FORMAT, "nd_dam_suite/dam_record")
TOOL = "damit_crest"
VERSION = "0.1"

#: Failure modes the desk knows. A missing or unknown one is PIPING, never overtopping (PierreD, 2026-11-05).
FAILURE_MODES = ("piping", "overtopping")
DEFAULT_FAILURE_MODE = "piping"


# NID_ID_RE, is_nid_id and nid_rule are DamIT Catalog's (damit_catalog/handoff.py, loaded by damit_desktop.nid_rule):
# the same rule DamIT Screener, Runner and Hazard apply, so Crest cannot drift from the plugins.
# The built-in fictional desk examples (src/lib/crest/samples.ts). Their ids are NOT NID IDs; they are handed off as
# samples (is_sample), never as NID inventory records.
DESK_SAMPLE_IDS = frozenset({"SAMPLE-4031", "DESK-014"})


def handoff_ids(dam: dict | None) -> dict:
    """The ids a dam is handed to the DamIT plugins under (PierreD, 2026-11-09: the dam inventory is the NID only).

    dam_id is the NID ID (ND00199) and nid_id the same, when the record has one (nidId, else nid). A record without a
    real NID ID is never given a made-up one: nid_id is None and dam_id is the desk record's own id. is_new is the
    desk's "New dam" box; is_sample marks a built-in fictional example. The plugins accept a record without an NID ID
    only when one of those is set (with a warning); anything else is rejected there."""
    dam = dam or {}
    nid = ""
    for raw in (dam.get("nidId"), dam.get("nid")):
        if is_nid_id(raw):
            nid = str(raw).strip().upper()
            break
    is_new = dam.get("isNew") is True
    is_sample = str(dam.get("nid") or "").strip().upper() in DESK_SAMPLE_IDS
    dwr = "" if nid else nd_structure_id(dam)
    dam_id = nid or dwr or str(dam.get("id") or "").strip() or "dam"
    return {"dam_id": dam_id, "nid_id": nid or None, "is_new": is_new, "is_sample": is_sample}


def nd_structure_id(dam: dict | None) -> str:
    """In the North Dakota profile only: the DWR id of a DWR dam, dugout or unknown structure picked from the ND
    structures list (nd-structures.ts puts it in ``nid``: DWR-16431, DUG-…, UNK-…), which the DWR DamSafety plugins
    take as the dam's id. Empty in the US profile, where another inventory's id is never a dam's id."""
    from damit_desktop import profile as desk_profile

    if not desk_profile.is_nd():
        return ""
    raw = str((dam or {}).get("nid") or "").strip().upper()
    return raw if raw and OTHER_INVENTORY_RE.match(raw) else ""


def nid_problem(dam: dict | None) -> str | None:
    """Why the plugins would refuse this record (None when they accept it).

    The decision is DamIT Catalog's nid_rule applied to exactly the fields Crest hands off (handoff_ids), so Crest
    refuses what the plugins refuse: no NID ID and neither new nor a sample, an invalid nid_id, another inventory's id
    (DWR- / DUG- / UNK-) as dam_id even for a new dam or a sample, or two different NID IDs. One desk-side guard on
    top: a desk record's own id is never taken as its NID ID (the NID ID comes from the NID pick, nidId / nid).

    In the North Dakota profile the DWR DamSafety plugins take the record (they apply their own rules, and take DWR
    ids), so nothing is refused here, as in the old dwr_crest desk."""
    from damit_desktop import profile as desk_profile

    if desk_profile.is_nd():
        return None
    ids = handoff_ids(dam)
    error, _warning, nid = nid_rule(ids)
    if error is None and nid != ids["nid_id"]:
        error = (f"dam {ids['dam_id']!r}: the desk id looks like an NID ID but the record was not picked from the NID "
                 "(no nidId / nid)")
    if error is None:
        return None
    shown = str((dam or {}).get("nid") or "").strip()
    rule = f" (DamIT Catalog NID rule: {error})"
    if (ids["is_new"] or ids["is_sample"]) and OTHER_INVENTORY_RE.match(ids["dam_id"]):
        return (f"'{ids['dam_id']}' cannot go to the DamIT plugins, not even as a new dam or a sample: the plugins "
                "refuse another inventory's id (DWR-, DUG-, UNK-) as a dam's id. Pick the dam from the NID (National "
                "Inventory of Dams), or start a proposed dam from a blank New dam." + rule)
    what = f"'{shown}' is not an NID ID" if shown and not is_nid_id(shown) else "This record has no NID ID"
    return (f"{what}. The DamIT plugins take NID dams only: pick the dam from the NID (National Inventory of Dams), "
            "or tick New dam for a proposed dam that is not in the NID yet." + rule)


def resolved_failure_mode(dam: dict | None) -> str:
    mode = str((dam or {}).get("failureMode") or DEFAULT_FAILURE_MODE).strip().lower()
    return mode if mode in FAILURE_MODES else DEFAULT_FAILURE_MODE


def classification_block(dam: dict | None) -> dict | None:
    """The desk's jurisdiction choice for dam.json: preset mode (a preset id) or custom mode (method ids only).

    Thresholds are not written here; they live in the hazard catalog data file damit:classify reads."""
    raw = (dam or {}).get("classification")
    if not isinstance(raw, dict):
        return None
    mode = "custom" if raw.get("mode") == "custom" else "preset"
    out: dict = {"mode": mode}
    if mode == "preset":
        preset = str(raw.get("preset") or "").strip()
        if not re.fullmatch(r"[A-Za-z0-9_]{1,32}", preset):
            return None
        out["preset"] = preset
        label = raw.get("presetLabel")
        if isinstance(label, str) and label.strip():
            out["preset_label"] = label.strip()[:120]
    else:
        ids = [str(m) for m in (raw.get("methods") or []) if isinstance(m, str) and re.fullmatch(r"[SDMR]\d{1,2}[a-z]?", m)]
        out["methods"] = ids
    if raw.get("advisory") is True:
        out["apply_advisory"] = True
    if isinstance(raw.get("catalogVersion"), str):
        out["catalog_version"] = raw["catalogVersion"][:40]
    return out


class HandoffError(ValueError):
    """The folder was not written. The message says why."""


def safe_name(value) -> str:
    text = re.sub(r"[^\w\- ]+", "_", str(value or "")).strip()
    return text or "dam"


def _num(value):
    if isinstance(value, bool) or value is None or value == "":
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _point(feature):
    geom = (feature or {}).get("geometry") or {}
    if geom.get("type") != "Point":
        return None
    coords = geom.get("coordinates") or []
    if len(coords) < 2:
        return None
    lon, lat = _num(coords[0]), _num(coords[1])
    if lon is None or lat is None:
        return None
    return lon, lat


def _line(feature):
    geom = (feature or {}).get("geometry") or {}
    if geom.get("type") != "LineString":
        return None
    out = []
    for point in geom.get("coordinates") or []:
        if not isinstance(point, (list, tuple)) or len(point) < 2:
            continue
        lon, lat = _num(point[0]), _num(point[1])
        if lon is None or lat is None:
            return None
        out.append([lon, lat])
    return out if len(out) >= 2 else None


# EPSG:5070 (NAD83 / Conus Albers): the CRS the Runner's proposed-embankment block uses for line_xy
# (damit_runner/core/proposed.py json_safe_spec). conditioning.line_for_spec uses line_xy on an EPSG:5070 grid and
# projects line_lonlat onto any other DEM CRS, so the block carries both. GRS80; the drawn line is web-map lon/lat,
# taken as NAD83 (the WGS84/NAD83 difference, about 1 m, is below the DEM cell).
_ALBERS_A = 6378137.0
_ALBERS_F = 1 / 298.257222101
_ALBERS_LAT1, _ALBERS_LAT2, _ALBERS_LAT0, _ALBERS_LON0 = 29.5, 45.5, 23.0, -96.0


def _albers_q(sin_phi: float, e: float) -> float:
    es = e * sin_phi
    return (1 - e * e) * (sin_phi / (1 - es * es) - (1 / (2 * e)) * math.log((1 - es) / (1 + es)))


def lonlat_to_5070(lon: float, lat: float) -> tuple[float, float]:
    """Longitude/latitude (degrees) to EPSG:5070 metres (Snyder, Map Projections, eq. 14-1 to 14-12)."""
    e = math.sqrt(_ALBERS_F * (2 - _ALBERS_F))
    a = _ALBERS_A
    p1, p2, p0 = (math.radians(v) for v in (_ALBERS_LAT1, _ALBERS_LAT2, _ALBERS_LAT0))
    m1 = math.cos(p1) / math.sqrt(1 - (e * math.sin(p1)) ** 2)
    m2 = math.cos(p2) / math.sqrt(1 - (e * math.sin(p2)) ** 2)
    q0, q1, q2 = (_albers_q(math.sin(v), e) for v in (p0, p1, p2))
    n = (m1 * m1 - m2 * m2) / (q2 - q1)
    c = m1 * m1 + n * q1
    rho0 = a * math.sqrt(c - n * q0) / n
    rho = a * math.sqrt(c - n * _albers_q(math.sin(math.radians(lat)), e)) / n
    theta = n * math.radians(lon - _ALBERS_LON0)
    return rho * math.sin(theta), rho0 - rho * math.cos(theta)


def _replace(tmp: Path, path: Path, tries: int = 20) -> None:
    """os.replace, retried briefly on PermissionError. On Windows a replace onto a file another thread is replacing
    or reading at that instant fails with 'Access is denied' (seen in CI on the concurrent-write test); a few
    milliseconds later it goes through. Elsewhere the first try succeeds."""
    for i in range(tries):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if i == tries - 1:
                raise
            time.sleep(0.01 * (i + 1))


def _dump(path: Path, obj) -> None:
    """Write JSON atomically. A crash mid-write must not leave a truncated dam.json — write_dam_folder then
    refuses to overwrite it (not a valid record) and the folder is stuck until someone deletes the file by hand.
    Write to a unique sibling .part, then os.replace (the pattern write_bytes already uses for binary exports).
    The temp name carries pid+thread id so two threads writing the same file (e.g. shared geometry exports) do
    not share one .part and race each other's replace."""
    tmp = path.with_name(f"{path.name}.{os.getpid()}.{threading.get_ident()}.part")
    try:
        tmp.write_text(json.dumps(obj, indent=2) + "\n", encoding="utf-8")
        _replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise


def _feature(kind: str, feature) -> dict | None:
    if not isinstance(feature, dict):
        return None
    geom = feature.get("geometry")
    if not isinstance(geom, dict) or not geom.get("type"):
        return None
    props = dict(feature.get("properties") or {})
    props["crest_role"] = kind
    return {"type": "Feature", "geometry": geom, "properties": props}


def _dem_point(dam: dict):
    """A point the user typed in the DEM's own coordinates, or None.

    Longitude and latitude are not this point. A UTM guess is not this point.
    """
    box = dam.get("lisflood") if isinstance(dam.get("lisflood"), dict) else {}
    x, y = _num(box.get("pointX")), _num(box.get("pointY"))
    if x is None or y is None:
        x, y = _num(dam.get("pointX")), _num(dam.get("pointY"))
    if x is None or y is None:
        return None
    return [x, y]


def _tied_datum_text(dam: dict, datum_block: dict) -> str | None:
    """The datum of the desk's tied elevations (crestNavdFt, streambedNavdFt, poolNavdFt).

    The desk converts stated elevations to NAVD88 (an NGVD29 offset, or a local 0-300 ft crest tied to the DEM crest),
    so the values are NAVD88 unless the tie failed. Labelling them with the stated datum put a DEM-tied ~1,630 ft crest
    in dam.json as "local", and an NGVD29 dam's shifted value as "NGVD29 ft".
    """
    stated = dam.get("statedDatum") or ""
    warnings = datum_block.get("warnings") if isinstance(datum_block.get("warnings"), list) else []
    if any(str(w).startswith("No DEM tie") for w in warnings):
        # A local crest that could not be tied is left as stated.
        return {"Local": "local", "NGVD29": "NGVD29 ft", "NAVD88": "NAVD88 ft"}.get(stated)
    if stated == "NGVD29" and datum_block.get("offsetFt") is None:
        # No VERTCON shift or entered offset: the values are still NGVD29.
        return "NGVD29 ft"
    return "NAVD88 ft"


# dam.json field -> the desk record's provenance key, so a field's source names where the value came from.
_PROVENANCE_KEY = {
    "height_ft": "heightFt",
    "storage_acft": "storageAcFt",
    "surface_area_ac": "surfaceAreaAc",
    "dam_length_ft": "lengthFt",
    "top_of_dam_ft": "crestFt",
    "top_of_dam_datum": "statedDatum",
    "streambed_ft": "streambedFt",
    "streambed_datum": "statedDatum",
    "normal_pool_ft": "normalPoolFt",
    "county": "county",
}


def _source_note(dam: dict, key: str) -> str:
    """Where a field came from: the inventory field it was read from (e.g. "DWR streambed__navd88"), else "DamIT Crest desk"."""
    prov = dam.get("provenance") if isinstance(dam.get("provenance"), dict) else {}
    entry = prov.get(_PROVENANCE_KEY.get(key, ""))
    if isinstance(entry, dict):
        src = str(entry.get("src") or "").strip()
        field = str(entry.get("field") or "").strip()
        if src == "DEM":
            return f"DamIT Crest desk, {field}" if field else "DamIT Crest desk, typed from DEM"
        if src and field:
            return f"{src} {field} via DamIT Crest desk"
    return "DamIT Crest desk"


def write_dam_folder(work: Path, dam: dict, analysis: dict, append_status: bool = True) -> tuple[Path, list[str]]:
    """<work>/dams/<id>/dam.json plus the drawn geometries and the hydrograph.

    An existing dam.json keeps values another tool already set. DamIT Crest fills only
    empty fields and, when append_status is true, appends one screened status entry.
    A plain folder export passes append_status=false so repeated exports do not keep
    growing the status list. A file that is not a suite record is left untouched.

    The read-merge-write is serialised per folder (see _folder_lock) so two concurrent
    jobs on the same dam cannot clobber each other's dam.json.
    """
    dam = dam or {}
    analysis = analysis or {}
    datum_block = analysis.get("datum") if isinstance(analysis.get("datum"), dict) else {}
    breach_block = analysis.get("breach") if isinstance(analysis.get("breach"), dict) else {}
    screen = analysis.get("screen") if isinstance(analysis.get("screen"), dict) else {}
    ids = handoff_ids(dam)
    dam_id = ids["dam_id"]
    folder = Path(work) / "dams" / safe_name(dam_id)
    folder.mkdir(parents=True, exist_ok=True)
    notes: list[str] = []
    geom = dam.get("geometry") if isinstance(dam.get("geometry"), dict) else {}
    breach = _point(geom.get("breachPoint"))
    reservoir = _point(geom.get("reservoirPoint"))
    line = _line(geom.get("damLine"))
    crest = _num(datum_block.get("crestNavdFt"))
    # The breach bottom, tied the same way as the crest (Docs & QA N3). Written with its own datum field.
    streambed = _num(datum_block.get("streambedNavdFt"))
    datum_text = _tied_datum_text(dam, datum_block)
    incoming = {
        "dam_id": dam_id,
        "name": dam.get("name") or None,
        "nid_id": ids["nid_id"],
        "is_new": ids["is_new"],
        **({"is_sample": True} if ids["is_sample"] else {}),
        "county": dam.get("county") or None,
        "height_ft": _num(dam.get("heightFt")),
        "storage_acft": _num(dam.get("storageAcFt")),
        "surface_area_ac": _num(dam.get("surfaceAreaAc")),
        "dam_length_ft": _num(dam.get("lengthFt")),
        "top_of_dam_ft": crest,
        "normal_pool_ft": _num(datum_block.get("poolNavdFt")),
        "top_of_dam_datum": datum_text if crest is not None else None,
        "streambed_ft": streambed,
        "streambed_datum": datum_text if streambed is not None else None,
    }
    if breach:
        incoming["lon"], incoming["lat"] = breach
    elif reservoir:
        incoming["lon"], incoming["lat"] = reservoir
    elif _num(dam.get("lon")) is not None and _num(dam.get("lat")) is not None:
        incoming["lon"], incoming["lat"] = float(dam["lon"]), float(dam["lat"])
    # crs is the CRS of projected x/y. Lon/lat does not set it.

    path = folder / "dam.json"
    with _folder_lock(folder):
        if path.is_file():
            try:
                record = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError as exc:
                raise HandoffError(f"{path} is not valid JSON. It was not overwritten.") from exc
            if not isinstance(record, dict) or record.get("format") not in ACCEPTED_FORMATS:
                raise HandoffError(f"{path} is not a DamIT dam record. It was not overwritten.")
        else:
            record = {
                "format": FORMAT,
                "format_version": 1,
                "fields": {},
                "sources": {},
                "status": [],
                "conflicts": [],
            }
        fields = record.setdefault("fields", {})
        sources = record.setdefault("sources", {})
        if not isinstance(fields, dict) or not isinstance(sources, dict):
            raise HandoffError(f"{path} has a damaged fields or sources block. It was not overwritten.")
        when = datetime.now(timezone.utc).isoformat(timespec="seconds")
        for key, value in incoming.items():
            if value in (None, ""):
                continue
            if fields.get(key) in (None, ""):
                fields[key] = value
                sources[key] = {"tool": TOOL, "version": VERSION, "when": when, "note": _source_note(dam, key)}
        cls = classification_block(dam)
        if cls is not None:
            # The desk's current choice replaces the previous one; it is context for the plugins, not a result.
            record["classification"] = {**cls, "tool": TOOL, "when": when}
        existing = record.get("proposed_embankment")
        if isinstance(existing, dict) and existing.get("line_xy"):
            notes.append(
                "Kept the proposed embankment already in dam.json. It already has a crest line in map coordinates."
            )
        elif line and crest is not None and ids["is_new"]:
            # A new (proposed) dam: the Runner raises this embankment onto the DEM it reads. line_xy is the drawn
            # line in EPSG:5070 (the block's crs, as the Runner's own proposed-dam tool writes it); on a DEM in
            # another CRS the Runner projects line_lonlat instead (conditioning.line_for_spec).
            record["proposed_embankment"] = {
                "phrase": PHRASE,
                "dam_id": dam_id,
                "crs": "EPSG:5070",
                "line_xy": [[round(x, 2), round(y, 2)] for x, y in (lonlat_to_5070(lon, lat) for lon, lat in line)],
                "line_lonlat": [[round(x, 7), round(y, 7)] for x, y in line],
                "crest_m": round(float(crest) * FT, 3),
                "crest_len_m": round(float(_num(dam.get("lengthFt")) or 0) * FT, 2),
                "height_m": round(float(_num(dam.get("heightFt")) or 0) * FT, 3),
            }
            notes.append(
                "Proposed embankment: the drawn line is in dam.json as line_xy (EPSG:5070) and longitude and latitude. "
                "The Runner raises it onto the DEM, projecting the line when the DEM is in another CRS."
            )
        elif line:
            # An existing dam is already in the DEM: no embankment is inserted. The Runner reads dam_line.geojson
            # from this folder and projects it to the DEM CRS for the dam position and the toe band.
            notes.append(
                "Dam line written to dam_line.geojson (longitude and latitude). The Runner projects it to the DEM CRS "
                "for the dam position and the toe band. An existing dam is already in the DEM, so no embankment is inserted."
            )
        # What this record used of the suite's shared defaults (the desk's settings.ts assumptions()), the same
        # top-level entry a Runner run writes. Another tool's entry is kept: DamIT Crest fills it only when it is
        # empty or its own; the screened status entry below always carries DamIT Crest's.
        assume = analysis.get("assumptions") if isinstance(analysis.get("assumptions"), dict) else None
        if assume:
            existing_assume = record.get("assumptions")
            if not isinstance(existing_assume, dict) or existing_assume.get("tool") in (None, "", assume.get("tool")):
                record["assumptions"] = assume
            else:
                notes.append(
                    f"Kept the assumptions entry {existing_assume.get('tool')} already wrote in dam.json. "
                    "DamIT Crest's own is on its screened status entry."
                )
        if append_status:
            reasons = screen.get("reasons") if isinstance(screen.get("reasons"), list) else []
            # A record written by another tool may carry "status": null (or a non-list); setdefault would
            # then return that value and .append() would raise AttributeError instead of the graceful
            # HandoffError. Coerce to a list, as fields/sources are guarded above.
            if not isinstance(record.get("status"), list):
                record["status"] = []
            record["status"].append({
                "step": "screened",
                "tool": TOOL,
                "version": VERSION,
                "when": when,
                "result": {
                    "level": screen.get("level"),
                    "level_label": screen.get("label"),
                    "method": dam.get("method"),
                    "failure_mode": resolved_failure_mode(dam),
                    "fitted_peak_cfs": _num(breach_block.get("peakCfs")),
                    "width_ft": _num(breach_block.get("widthFt")),
                    "notes": reasons,
                    "preview": True,
                    **({"starting_pool_ft": _num(breach_block.get("startPoolNavdFt")),
                        "starting_pool_rule": breach_block.get("startPoolLabel")}
                       if breach_block.get("startPoolLabel") else {}),
                    **({"assumptions": assume} if assume else {}),
                },
            })
        _dump(path, record)

    pieces = []
    for kind, feature in (
        ("reservoir", geom.get("reservoirPoint")),
        ("breach", geom.get("breachPoint")),
        ("dam_line", geom.get("damLine")),
        ("downstream_area", geom.get("aoi")),
    ):
        feat = _feature(kind, feature)
        name = {
            "reservoir": "reservoir_point.geojson",
            "breach": "breach_point.geojson",
            "dam_line": "dam_line.geojson",
            "downstream_area": "downstream_area.geojson",
        }[kind]
        if feat:
            _dump(folder / name, feat)
            pieces.append(feat)
    _dump(folder / "layout.geojson", {"type": "FeatureCollection", "features": pieces})

    series = breach_block.get("series") if isinstance(breach_block.get("series"), list) else []
    lines = ["time_hours,discharge_cms"]
    for point in series:
        if not isinstance(point, dict):
            continue
        t_hr, q_cfs = _num(point.get("tHr")), _num(point.get("qCfs"))
        if t_hr is None or q_cfs is None:
            continue
        lines.append(f"{t_hr:.4f},{q_cfs / 35.3146667:.4f}")
    (folder / "hydrograph.csv").write_text("\n".join(lines) + "\n", encoding="utf-8")
    cfs_lines = ["time_hr,discharge_cfs"]
    for point in series:
        if not isinstance(point, dict):
            continue
        t_hr, q_cfs = _num(point.get("tHr")), _num(point.get("qCfs"))
        if t_hr is None or q_cfs is None:
            continue
        cfs_lines.append(f"{t_hr:.4f},{q_cfs:.4f}")
    inputs = folder / "inputs"
    inputs.mkdir(exist_ok=True)
    runner_csv = inputs / "breach_hydrograph.csv"
    if runner_csv.is_file():
        notes.append("Left inputs/breach_hydrograph.csv already in the dam folder.")
    else:
        runner_csv.write_text("\n".join(cfs_lines) + "\n", encoding="utf-8")
        notes.append(
            "Wrote inputs/breach_hydrograph.csv (time_hr, discharge_cfs). "
            "The Runner reads it only for the own-hydrograph method."
        )
    return folder, notes


# \Z, not $: in Python $ also matches just before a trailing newline, so "evil.par\n" would pass. \Z anchors the
# true end of the string.
_FILE_OK = re.compile(
    r"^(?:[A-Za-z0-9][A-Za-z0-9_.-]{0,80}\.(?:par|bci|bdy|geojson|kml|csv)|inputs/[A-Za-z0-9][A-Za-z0-9_.-]{0,80}\.csv)\Z"
)


def write_named_files(folder: Path, files) -> list[str]:
    """Extra desk exports (LISFLOOD package, flood strip, PLSS). Names are a fixed pattern."""
    written = []
    if not isinstance(files, dict):
        return written
    for name, text in files.items():
        if not isinstance(name, str) or not isinstance(text, str) or not _FILE_OK.match(name):
            continue
        if len(text) > 5_000_000:
            continue
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        written.append(name)
    return written


#: Fields of the one-dam point layer, named as DamIT Screener's dam record (damit_screener.core.steps.DAM_FIELDS).
POINT_FIELDS = ("dam_id", "name", "nid_id", "is_new", "is_sample", "height_ft", "storage_acft", "top_of_dam_elev_ft", "normal_pool_elev_ft",
                "surface_area_ac", "hydrograph_csv", "failure_mode")


def write_dam_point(folder: Path, dam: dict, analysis: dict | None = None) -> Path | None:
    """<folder>/dam_point.geojson: this one dam as a point layer (EPSG:4326) for a screener's DAMS parameter.

    Field names follow the DamIT dam record (feet, acre-feet), so no FIELD_MAP is needed. None when the dam has
    no position (breach point, reservoir point, or lon/lat)."""
    dam = dam or {}
    datum = (analysis or {}).get("datum") if isinstance((analysis or {}).get("datum"), dict) else {}
    geom = dam.get("geometry") if isinstance(dam.get("geometry"), dict) else {}
    pos = _point(geom.get("breachPoint")) or _point(geom.get("reservoirPoint"))
    if not pos and _num(dam.get("lon")) is not None and _num(dam.get("lat")) is not None:
        pos = (float(dam["lon"]), float(dam["lat"]))
    if not pos:
        return None
    ids = handoff_ids(dam)
    hydro = Path(folder) / "inputs" / "breach_hydrograph.csv"
    props = {
        "dam_id": ids["dam_id"],
        "name": dam.get("name") or None,
        "nid_id": ids["nid_id"],
        "is_new": ids["is_new"],
        "is_sample": ids["is_sample"],
        "height_ft": _num(dam.get("heightFt")),
        "storage_acft": _num(dam.get("storageAcFt")),
        "top_of_dam_elev_ft": _num(datum.get("crestNavdFt")),
        "normal_pool_elev_ft": _num(datum.get("poolNavdFt")),
        "surface_area_ac": _num(dam.get("surfaceAreaAc")),
        "hydrograph_csv": str(hydro) if hydro.is_file() else None,
        "failure_mode": resolved_failure_mode(dam),
    }
    layer = {
        "type": "FeatureCollection",
        "name": "damit_dam_point",
        "features": [{"type": "Feature", "properties": props,
                      "geometry": {"type": "Point", "coordinates": [pos[0], pos[1]]}}],
    }
    path = Path(folder) / "dam_point.geojson"
    _dump(path, layer)
    return path


def write_classify_record(folder: Path, dam: dict) -> Path:
    """<folder>/damit_dam.json: the flat dam record damit:classify's DAM_JSON reads.

    current_class is the class of record as an ordinal 0-4 (hazard_class.class_ordinal), omitted when it cannot be
    mapped; the original text goes in class_of_record_text for people (classify ignores it). is_new is always written
    as a boolean, false unless the desk's "New dam" box is ticked."""
    dam = dam or {}
    raw_class = dam.get("classOfRecord")
    ids = handoff_ids(dam)
    record = {
        "dam_id": ids["dam_id"],
        "nid_id": ids["nid_id"],
        "name": dam.get("name") or None,
        "storage_acft": _num(dam.get("storageAcFt")),
        "height_ft": _num(dam.get("heightFt")),
        "current_class": class_ordinal(raw_class),
        "class_of_record_text": raw_class.strip() if isinstance(raw_class, str) and raw_class.strip() else None,
        "is_new": ids["is_new"],
        "is_sample": True if ids["is_sample"] else None,
        "failure_mode": resolved_failure_mode(dam),
    }
    path = Path(folder) / "damit_dam.json"
    _dump(path, {k: v for k, v in record.items() if v is not None})
    return path
