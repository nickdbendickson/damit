"""US address points for damit:classify outside North Dakota (0.6.0).

ADDRESS_POINTS empty and no ND E911 layer in the offline pack: classify asks this module for the address
points inside the depth raster, in this order:

  1. a layer the user set for the dam's state (DamIT setting ``address_points_by_state``: a JSON object
     {"PA": "<ArcGIS FeatureServer layer URL or a local .gpkg / .shp / .geojson>", ...});
  2. a built-in state layer (data/address_point_sources.json, ``prefer_over_nad``) when the dam's county
     is not in the NAD;
  3. the USDOT National Address Database (NAD) ArcGIS layer, queried for the raster extent.

The NAD County Participation Status layer says, for the dam's county, whether the NAD holds its points.
When it does not ("No statewide data", "Data not in public domain", "Awaiting data"), an empty answer
means NO DATA, not "no houses": classify writes a warning that says so.

What a point means here is the same as an ND E911 point (engine/core.reviewed_status): an official
address point, habitable unless its address type says it is not. The NAD ``Addr_Type`` fills ``type``
(Residential -> home, Commercial -> commercial, Industrial -> industrial, Educational -> school,
Government -> institution); Unknown / Other / blank leave it empty, so the point counts as a home
(as an untyped ND E911 point does). Several points at one spot (apartment units, suites) become one
structure with ``address_units`` = their number, so a building is counted once.

Pure Python except load_layer() (QGIS memory layer). The HTTP getter is passed in, so tests run offline.
"""
import json
import math
import os
import urllib.parse

NAD_LAYER = ("https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/"
             "Address_Points_from_National_Address_Database_view/FeatureServer/0")
NAD_STATUS_LAYER = ("https://services.arcgis.com/xOi1kZaI0eWDREZv/arcgis/rest/services/"
                    "NAD_County_Participation_Status/FeatureServer/2")
NAD_FIELDS = ("Add_Number", "AddNo_Full", "StNam_Full", "SubAddress", "Unit", "County", "State", "Zip_Code",
              "UUID", "Placement", "Addr_Type", "NAD_Source", "DateUpdate")
NAD_CITATION = ("US Department of Transportation, National Address Database (NAD), "
                "https://www.transportation.gov/gis/national-address-database")
STATUS_IN_NAD = 10
STATUS_NAMES = {10: "Data in the NAD", 15: "Data in progress", 20: "Awaiting data from partner",
                30: "No statewide data", 36: "Local participation (no statewide data)",
                40: "Data not in public domain", 46: "Local participation (state data not in public domain)",
                50: "Not yet contacted"}
PAGE = 2000
MAX_POINTS = 200000          # a dam's inundation box; stop (and say so) rather than pull a whole state
EXTENT_PAD_DEG = 0.0005       # ~50 m
SAME_SPOT_M = 1.0            # points closer than this are one building (unit / suite addresses)
SETTING_KEY = "address_points_by_state"
SOURCES_JSON = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data",
                            "address_point_sources.json")
# NAD Addr_Type -> catalog receptor type. Not listed (Unknown, Other, Multiple, blank): no type = habitable.
ADDR_TYPE = {"residential": "home", "commercial": "commercial", "industrial": "industrial",
             "educational": "school", "government": "institution"}


class AddressError(IOError):
    pass


def load_sources(path=SOURCES_JSON):
    """The per-state table: {"as_of", "states": {postal: {...}}}."""
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


def user_sources():
    """{postal: url-or-path} from the DamIT setting address_points_by_state (empty when not set)."""
    try:
        from damit_core.lib import settings as DS
        raw = DS.get(SETTING_KEY)
    except Exception:
        return {}
    return parse_user_sources(raw)


def parse_user_sources(raw):
    if not raw or not str(raw).strip():
        return {}
    try:
        d = json.loads(raw)
    except ValueError:
        return {}
    if not isinstance(d, dict):
        return {}
    return {str(k).strip().upper(): str(v).strip() for k, v in d.items() if str(v or "").strip()}


def _json(http, url, timeout=120):
    raw = http(url, timeout)
    try:
        d = json.loads(raw.decode("utf-8") if isinstance(raw, bytes) else raw)
    except (UnicodeDecodeError, ValueError) as e:
        raise AddressError("not JSON from {}: {}".format(url, e))
    if isinstance(d, dict) and d.get("error"):
        err = d["error"]
        raise AddressError("{}: {}".format(url, (err.get("message") or "") + " " +
                                           " ".join(err.get("details") or []) if isinstance(err, dict) else err))
    return d


def county_status(lon, lat, http, layer=NAD_STATUS_LAYER):
    """NAD participation of the county at (lon, lat): {state, county, status, status_name, in_nad} or None."""
    q = {"f": "json", "geometry": "{},{}".format(lon, lat), "geometryType": "esriGeometryPoint", "inSR": "4326",
         "spatialRel": "esriSpatialRelIntersects", "outFields": "STATE_ABBR,NAMELSAD,CountyStatus,DataDate",
         "returnGeometry": "false"}
    d = _json(http, layer.rstrip("/") + "/query?" + urllib.parse.urlencode(q), timeout=60)
    feats = d.get("features") or []
    if not feats:
        return None
    a = feats[0].get("attributes") or {}
    try:
        code = int(a.get("CountyStatus"))
    except (TypeError, ValueError):
        code = None
    return {"state": (a.get("STATE_ABBR") or "").upper() or None, "county": a.get("NAMELSAD"), "status": code,
            "status_name": STATUS_NAMES.get(code, "unknown ({})".format(code)), "in_nad": code == STATUS_IN_NAD}


def query_points(layer_url, bbox, http, fields=("*",), max_points=MAX_POINTS, log=None):
    """GeoJSON point features of an ArcGIS FeatureServer layer inside bbox (lon/lat xmin, ymin, xmax, ymax),
    paged. Returns (features, truncated)."""
    xmin, ymin, xmax, ymax = [float(v) for v in bbox]
    feats, offset = [], 0
    while True:
        q = {"f": "geojson", "where": "1=1", "geometry": "{},{},{},{}".format(xmin, ymin, xmax, ymax),
             "geometryType": "esriGeometryEnvelope", "inSR": "4326", "outSR": "4326",
             "spatialRel": "esriSpatialRelIntersects", "outFields": ",".join(fields), "returnGeometry": "true",
             "orderByFields": "OBJECTID", "resultOffset": str(offset), "resultRecordCount": str(PAGE)}
        d = _json(http, layer_url.rstrip("/") + "/query?" + urllib.parse.urlencode(q), timeout=300)
        batch = d.get("features") or []
        feats.extend(batch)
        if log:
            log("address points: {} from {} (offset {})".format(len(batch), layer_url, offset))
        more = d.get("exceededTransferLimit") or (d.get("properties") or {}).get("exceededTransferLimit")
        if not batch or not more:
            return feats, False
        if len(feats) >= max_points:
            return feats, True
        offset += len(batch)


def _xy(f):
    c = ((f or {}).get("geometry") or {}).get("coordinates") or []
    if len(c) < 2:
        return None
    try:
        return float(c[0]), float(c[1])
    except (TypeError, ValueError):
        return None


def normalize(features, source_label, bbox=None):
    """Official-address-point records ready for classify: one per building spot.

    Adds is_911 = "true" (an official address point, the same rule as an ND E911 point), address_source,
    type (from Addr_Type, when it says), Placement folded to "Structure" when it names the building, and
    address_units = the number of addresses at that spot. Points outside bbox are dropped."""
    groups = {}
    order = []
    for f in features:
        xy = _xy(f)
        if xy is None:
            continue
        if bbox is not None and not (bbox[0] <= xy[0] <= bbox[2] and bbox[1] <= xy[1] <= bbox[3]):
            continue
        # ~1 m cells in lon/lat at this latitude
        m_per_deg_y = 111320.0
        m_per_deg_x = max(1.0, m_per_deg_y * math.cos(math.radians(xy[1])))
        key = (int(round(xy[0] * m_per_deg_x / SAME_SPOT_M)), int(round(xy[1] * m_per_deg_y / SAME_SPOT_M)))
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(f)
    out = []
    for key in order:
        members = groups[key]
        first = members[0]
        props = dict(first.get("properties") or {})
        types = set()
        for m in members:
            t = ADDR_TYPE.get(str((m.get("properties") or {}).get("Addr_Type") or "").strip().lower())
            types.add(t)
        # a spot with any untyped / residential address keeps the conservative reading (habitable)
        if None in types or "home" in types:
            typ = None if None in types else "home"
        else:
            typ = sorted(types)[0]
        place = str(props.get("Placement") or "").strip()
        if place.lower().startswith("structure"):
            place = "Structure"
        rec = {k: v for k, v in props.items() if k.lower() not in ("type", "source", "placement")}
        rec.update({"is_911": "true", "address_source": source_label, "Placement": place or None,
                    "address_units": str(len(members))})
        if typ:
            rec["type"] = typ
        out.append({"type": "Feature", "geometry": first.get("geometry"), "properties": rec})
    return out


def _is_url(s):
    return str(s).lower().startswith(("https://", "http://"))


def plan(state, status, table=None, user=None):
    """Which layer to ask for a dam in `state` whose NAD county status is `status` (dict or None).
    Returns [(label, url_or_path, kind)], best first; kind is "arcgis" or "file"."""
    table = table if table is not None else load_sources()
    user = user if user is not None else user_sources()
    out = []
    st = (state or "").upper()
    if st and user.get(st):
        v = user[st]
        out.append(("your {} address-point layer".format(st), v, "arcgis" if _is_url(v) else "file"))
    row = (table.get("states") or {}).get(st) or {}
    lay = row.get("state_layer") or {}
    in_nad = bool(status and status.get("in_nad"))
    if lay.get("arcgis") and (row.get("prefer_over_nad") or not in_nad):
        out.append(("{} ({})".format(lay.get("name") or st + " state layer", lay.get("agency") or st),
                    lay["arcgis"], "arcgis"))
    out.append(("USDOT National Address Database", NAD_LAYER, "arcgis"))
    return out


def fetch(bbox, http, log=None, table=None, user=None, status_layer=NAD_STATUS_LAYER):
    """Address points for bbox (lon/lat). Returns a dict:
        {features, source, url, status, truncated, warnings, tried}
    features are normalize()d GeoJSON features (possibly empty). Never raises for a service that cannot
    be reached: it is skipped and named in warnings / tried."""
    warnings, tried = [], []
    cx, cy = (bbox[0] + bbox[2]) / 2.0, (bbox[1] + bbox[3]) / 2.0
    try:
        status = county_status(cx, cy, http, status_layer)
    except Exception as e:                       # noqa - the points query still runs
        status = None
        warnings.append("could not read the NAD county participation status: {}".format(e))
    state = status.get("state") if status else None
    for label, where, kind in plan(state, status, table, user):
        if kind == "file":
            tried.append((label, where, "local file"))
            return {"features": None, "file": where, "source": label, "url": where, "status": status,
                    "truncated": False, "warnings": warnings, "tried": tried}
        try:
            fields = NAD_FIELDS if where == NAD_LAYER else ("*",)
            raw, trunc = query_points(where, bbox, http, fields=fields, log=log)
        except Exception as e:                   # noqa - try the next layer
            tried.append((label, where, "failed: {}".format(e)))
            warnings.append("{} could not be read: {}".format(label, e))
            continue
        tried.append((label, where, "{} point(s)".format(len(raw))))
        feats = normalize(raw, "NAD" if where == NAD_LAYER else label, bbox)
        if trunc:
            warnings.append("{}: stopped at {} points; the extent holds more".format(label, len(raw)))
        if not feats and where != NAD_LAYER:
            continue                             # an empty state layer: still ask the NAD
        if not feats and status and not status.get("in_nad"):
            warnings.append(coverage_warning(status))
        return {"features": feats, "file": None, "source": label, "url": where, "status": status,
                "truncated": trunc, "warnings": warnings, "tried": tried}
    if status and not status.get("in_nad"):
        warnings.append(coverage_warning(status))
    return {"features": [], "file": None, "source": None, "url": None, "status": status, "truncated": False,
            "warnings": warnings, "tried": tried}


def coverage_warning(status):
    return ("{}, {}: NAD status '{}'. The NAD has no address points here, so no address points does NOT "
            "mean no homes. Give ADDRESS_POINTS (a county / state 911 layer) or set address_points_by_state."
            .format(status.get("county") or "this county", status.get("state") or "?", status.get("status_name")))


def describe(result):
    st = result.get("status") or {}
    where = "{}, {} ({})".format(st.get("county"), st.get("state"), st.get("status_name")) if st else "county unknown"
    n = len(result.get("features") or [])
    return "Address points: {} for {}: {} building spot(s){}".format(
        result.get("source") or "none", where, n, " (truncated)" if result.get("truncated") else "")


# ------------------------------------------------------------------ QGIS glue ------------------
def load_layer(extent_layer, context=None, http=None, log=None):
    """(QgsVectorLayer or None, note, result) for the depth raster's extent. Needs QGIS."""
    from . import e911_pack
    # points outside the raster are never scored: ~50 m of pad, not the pack's ~1 km
    ext = e911_pack._extent_4326(extent_layer, context, pad=EXTENT_PAD_DEG) if extent_layer is not None else None
    if ext is None:
        return None, "no raster extent in lon/lat to look up address points", {"warnings": []}
    if http is None:
        from damit_core.lib import http as H

        def http(url, timeout):
            return H.get_bytes(url, timeout=timeout)
    res = fetch(ext, http, log=log)
    if res.get("file"):
        from qgis.core import QgsVectorLayer
        lyr = QgsVectorLayer(res["file"], "address_points", "ogr")
        if not lyr.isValid():
            return None, "could not open {}".format(res["file"]), res
        clip = e911_pack._rect_for_layer(lyr, ext, context)
        from qgis.core import QgsFeatureRequest
        mem = e911_pack._materialize(lyr, QgsFeatureRequest().setFilterRect(clip), "address_points")
        if mem is None:
            return None, "could not clip {} to the raster extent".format(res["file"]), res
        _mark_official(mem)
        return mem, "{} {} ({} features in the raster extent)".format(
            res["source"], res["file"], mem.featureCount()), res
    feats = res.get("features") or []
    if not feats:
        return None, describe(res), res
    lyr = e911_pack._layer_from_geojson_features(feats, name="address_points")
    if lyr is None:
        return None, "could not build an in-memory address-point layer", res
    return lyr, describe(res), res


def _mark_official(mem):
    """A layer the user named for their state is official address points: is_911 = true unless the layer
    already says (an is_911 field of its own wins)."""
    from qgis.core import QgsField
    from qgis.PyQt.QtCore import QVariant
    names = {f.name().lower() for f in mem.fields()}
    if "is_911" in names:
        return
    dp = mem.dataProvider()
    dp.addAttributes([QgsField("is_911", QVariant.String)])
    mem.updateFields()
    idx = mem.fields().indexOf("is_911")
    dp.changeAttributeValues({f.id(): {idx: "true"} for f in mem.getFeatures()})
