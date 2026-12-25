"""damit:classify - suggested dam hazard class from existing flood rasters and receptor layers.

Does not run any breach or flood model: the rasters come from a model run elsewhere. The
scenario ID (S1-S7) records which run they are; the preset or the custom list picks the
methods (catalog.json); the output is a GeoPackage of the receptors styled by class and a run
report (Markdown, HTML, JSON).
"""
import json
import os

from qgis.core import (QgsCoordinateTransform, QgsFeature, QgsFeatureRequest, QgsField,
                       QgsFields, QgsGeometry, QgsPointXY, QgsProcessingAlgorithm, QgsProcessingException,
                       QgsProcessingLayerPostProcessorInterface, QgsProcessingOutputNumber,
                       QgsProcessingOutputString, QgsProcessingParameterBoolean,
                       QgsProcessingParameterEnum, QgsProcessingParameterFeatureSource,
                       QgsProcessingParameterFile, QgsProcessingParameterFolderDestination, QgsProcessingParameterNumber,
                       QgsProcessingParameterRasterLayer, QgsProcessingParameterString,
                       QgsProject, QgsRasterLayer, QgsVectorFileWriter, QgsVectorLayer,
                       QgsProcessingOutputFile)

from .. import compat, evalcache, styles
from ..engine import (address_points as AP, catalog as C, core, dam_record, dvchart, e911_pack, habitability,
                      habitable_review, history, incomplete, judgment, rail_lookup, receptors as R, report,
                      review_needed, tm11, usa_structures)
from ..sampling import rasters as S

SCENARIO_IDS = ["S1", "S2", "S3", "S4", "S5", "S6", "S7"]
DIMS = ["2D", "1D", None]
LAYERS = [("STRUCTURES", "structure", "Structures (outlines or points)", compat.SRC_ANY),
          ("ROADS", "road", "Roads", compat.SRC_LINE),
          ("RAIL", "rail", "Railroads", compat.SRC_LINE),
          ("FACILITIES", "facility", "Critical facilities (points or outlines)", compat.SRC_ANY),
          ("LIFELINES", "lifeline", "Lifelines and utilities", compat.SRC_ANY),
          ("ENVIRONMENT", "environment", "Environmental / cultural features", compat.SRC_ANY)]
RASTERS = [("DEPTH", "depth", "Maximum depth raster", False),
           ("VELOCITY", "velocity", "Maximum velocity raster", True),
           ("DV", "dv", "Maximum depth x velocity raster (optional; else per cell)", True),
           ("WSE", "wse", "Maximum water-surface elevation raster (for floor elevations)", True),
           ("NONBREACH", "nonbreach", "Non-breach depth raster (incremental rise, S5 / D1 / D2)",
            True),
           ("ARRIVAL", "arrival", "Flood-wave arrival time raster (hours)", True)]


def _cat():
    """DamIT Catalog as the classifier reads it (presets, methods and thresholds)."""
    try:
        return C.load()
    except (C.CatalogError, ImportError) as e:
        raise QgsProcessingException("DamIT Catalog could not be read: {}".format(e))


def _ids(text):
    return [x.strip() for x in (text or "").replace(";", ",").split(",") if x.strip()]


def _atomic_write(path, text, newline=None):
    """Replace `path` with `text` only once the whole text is on disk (audit 2026-11-19, damit #134): a temp file
    unique per writer (<path>.<pid>.<thread>.tmp), flushed and fsynced, then os.replace. A classify killed mid-write
    no longer leaves a torn report; on a failed write the temp file is removed and `path` keeps its old content."""
    import threading
    tmp = "{}.{}.{}.tmp".format(path, os.getpid(), threading.get_ident())
    try:
        with open(tmp, "w", encoding="utf-8", newline=newline) as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def _stat(path, role, note=""):
    try:
        st = os.stat(path.split("|")[0])
        import datetime
        mod = datetime.datetime.fromtimestamp(st.st_mtime).astimezone().isoformat(
            timespec="seconds")
        return {"role": role, "source": path, "modified": mod, "size": st.st_size, "note": note}
    except OSError:
        return {"role": role, "source": path, "modified": None, "size": None, "note": note}


# E911 points merged onto a structure of another layer (DWR Hazard constants STRUCTURE_MERGE_DIST_FT and
# ADDRESS_SNAP_FT): within 30 ft when the point is on the building (Placement Structure), within 100 ft when it
# is placed at the driveway, parcel or property access.
ADDRESS_MERGE_FT = 30.0
ADDRESS_SNAP_FT = 100.0

class _Style(QgsProcessingLayerPostProcessorInterface):
    instances = []

    def __init__(self, labels):
        super().__init__()
        self.labels = labels

    def postProcessLayer(self, layer, context, feedback):
        styles.apply(layer, self.labels)


try:            # DamIT Core 0.3.0: number inputs in the chosen display unit system (SI or US)
    from damit_core.lib.unit_widgets import UnitParamsMixin as _UnitParams
except Exception:                                                 # noqa - no / older DamIT Core
    class _UnitParams(object):
        pass


class Classify(_UnitParams, QgsProcessingAlgorithm):
    def name(self):
        return "classify"

    def displayName(self):
        return "Classify dam hazard (preset or custom methods)"

    def group(self):
        return ""

    def groupId(self):
        return ""

    def shortHelpString(self):
        return ("Suggests a dam hazard class from EXISTING depth / velocity rasters and receptor "
                "layers, with a jurisdiction preset (scenarios, methods, parameters and labels "
                "from the DamIT Catalog plugin) or with methods you tick (custom: generic labels). "
                "Pick the preset from the list or type its ID in 'Preset ID' (an alias such as "
                "USBR_TM11 for USBR works too; it wins over the list). "
                "It does not run a breach or flood model.<br><br>"
                "Rule-strength results set the suggestion; advisory results are listed beside "
                "it and count only when 'Apply advisory results' is on. Missing inputs are "
                "flagged in the report, never passed silently.<br><br>"
                "NID dams only: the dam record (DAM_JSON) names the dam by its NID ID (USACE "
                "National Inventory of Dams, e.g. ND00199) as dam_id or nid_id. A DWR-, DUG- or "
                "other non-NID id fails; only a new / proposed dam (is_new) or a desk sample "
                "(is_sample) may have none, with a warning. The record may be flat or a dam.json with "
                "nested \"fields\"; with no DAM_JSON, the dam.json above the depth raster (or the run "
                "watcher's dam_record_hazard.json for that run) is used when it has a dam id, and the "
                "report names it.<br><br>"
                "Receptor attributes are read by name (type, occupants, floor_elev / "
                "floor_height_ft, aadt, road_class, func_class, sole_access, trains_per_day, "
                "passenger, ...): see the plugin README. A structure on a NoData cell next to "
                "water: neighbourhood sampling is used only on a depth grid coarser than "
                "NODATA_NEIGHBOURHOOD_MIN_CELL_M = 20 m (larger cell side, converted to "
                "metres; strictly greater than 20 m). The sampled depth is physical: "
                "max(0, the highest neighbouring water surface minus the receptor's own ground) "
                "(sampling=neighbourhood_wse). Water surface comes from "
                "the WSE raster, or from neighbour depth plus neighbour ground. Ground comes "
                "from the run source DEM / terrain (TERRAIN, or the path in steps.json / run_setup "
                "beside the depth raster), sampled at the receptor point "
                "(ground_source=source_dem_point). The Runner uses bilinear ground from "
                "its model-resolution DEM (ground_source=model_dem_bilinear). Raw neighbour "
                "depth is never used. When no ground is available the receptor is scored dry "
                "and flagged nodata_no_ground_review. An enclosed 4-connected non-wet "
                "component larger than TRUE_HOLE_MAX_CELLS (25) is not a hole: it still "
                "gets the WSE-minus-ground test and is flagged nodata_oversize_component. "
                "4-connectivity is used on purpose: a "
                "corner-only (diagonal) path to the border does not connect a pocket to the "
                "exterior. The true-hole helper ships inside the plugin at "
                "damit_hazard/lib/true_hole.py (a copy of damit_core/lib/true_hole.py). "
                "At 20 m or finer the NoData cell is still scored dry "
                "(sampling=centre_nodata_dry) and flagged for review (nodata_dry_review). A "
                "dry (finite 0) cell is scored dry. Ground, the ground source, the highest "
                "neighbouring water surface used and the path are recorded per receptor. Peak depth and peak velocity are "
                "independent maxima over wet cells (option C); when they come from different "
                "cells the receptor is flagged dv_cells_differ; depth x velocity (what the DV "
                "thresholds read) stays the largest product of one wet cell and peak depth x "
                "peak velocity is reported as dv_peak_ft2s.<br><br>"
                "Optional ADDRESS_POINTS is the official ND E911 / ND GIS Hub address-point "
                "layer (fields Site_NGUID, SOURCE, Placement). When it is empty, the official "
                "NDGISHUB_address_points layer is read from the configured offline pack "
                "(ND_DAM_HAZARD_OFFLINE_PACK, NDSUITE_PACK / NDSUITE_DATA, or the suite pack "
                "setting) and the source used is written to the log. A missing pack does not "
                "fail the run. Outside ND (no pack layer), ONLINE_ADDRESS_POINTS looks the points up "
                "for the raster extent: your state layer (setting address_points_by_state), else the "
                "USDOT National Address Database. Where the NAD does not cover the county, an empty "
                "answer is flagged as missing data, not as no homes.<br><br>"
                "When the rasters, receptor layers and sampling settings have not changed, "
                "classify reuses the sampled evaluation saved under OUTPUT/QA/_evaluation_cache.bin "
                "(up to 7 days, same plugin version). Habitability reviews, the habitable rule, "
                "the USA Structures check and the rail-trains lookup are applied again after a "
                "cache hit. A miss or a cache that cannot be kept on disk never fails the run.<br><br>"
                "Informational screening aid, not a regulatory determination: the engineer of "
                "record and the regulating agency make the determination.")

    def createInstance(self):
        return Classify()

    def initAlgorithm(self, config=None):
        try:
            cat = _cat()
        except QgsProcessingException:          # DamIT Catalog missing: the run explains it
            cat = {"presets": {"FEMA333": {"label": "FEMA 333 baseline"}}, "preset_aliases": {}}
        self.preset_ids = [None] + list(cat["presets"])
        # "ID: label": the ID is visible and tools can pick an option by ID or by label
        choices = ["Custom (methods ticked below)"] + ["{}: {}".format(pid, lab)
                                                      for pid, lab in C.preset_choices(cat)]
        self.addParameter(QgsProcessingParameterEnum(
            "PRESET", "Jurisdiction preset", options=choices,
            defaultValue=self.preset_ids.index("FEMA333")))
        aliases = ", ".join("{} = {}".format(a, t) for a, t in cat.get("preset_aliases", {}).items())
        self.addParameter(QgsProcessingParameterString(
            "PRESET_ID", "Preset ID (overrides the list; {}{})".format(
                ", ".join(cat["presets"]), "; aliases " + aliases if aliases else ""),
            defaultValue="", optional=True))
        self.addParameter(QgsProcessingParameterString(
            "METHODS", "Custom: method IDs (e.g. M1,M3,M8a)", optional=True))
        self.addParameter(QgsProcessingParameterString(
            "MODIFIERS", "Custom: modifier IDs (e.g. R1,R3)", optional=True))
        self.addParameter(QgsProcessingParameterString(
            "SCENARIOS", "Custom: scenario / domain IDs expected (e.g. S1,S5,D1)", optional=True))
        self.addParameter(QgsProcessingParameterString(
            "OVERRIDES", "Parameter overrides (JSON: {\"M2\": {\"threshold_ft\": 2.0}})",
            optional=True, multiLine=True))
        self.addParameter(QgsProcessingParameterBoolean(
            "APPLY_ADVISORY", "Apply advisory results to the suggestion", False))
        self.addParameter(QgsProcessingParameterEnum(
            "RUN_SCENARIO", "Scenario of these rasters",
            options=["(the configuration's first scenario)"] + SCENARIO_IDS, defaultValue=0))
        self.addParameter(QgsProcessingParameterEnum(
            "MODEL_DIM", "Model dimensionality", options=["2D", "1D", "Not known"],
            defaultValue=0))
        for key, _role, label, opt in RASTERS:
            self.addParameter(QgsProcessingParameterRasterLayer(key, label, optional=opt))
        self.addParameter(QgsProcessingParameterBoolean(
            "METRES", "Rasters are in metres (m, m/s, m\u00b2/s)", False))
        self.addParameter(QgsProcessingParameterRasterLayer(
            "TERRAIN", "Run DEM / terrain (same DEM the Runner used; empty = steps.json or "
            "run_setup beside the depth raster). Used for WSE-consistent NoData depth "
            "(neighbour water surface minus the receptor's own ground)", optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "TERRAIN_UNITS", "Terrain elevation units", options=[
                "Detect (band unit, vertical CRS, 3DEP cue, or match WSE minus depth)",
                "Metres", "Feet (international)", "US survey feet"],
            defaultValue=0))
        for key, _kind, label, typ in LAYERS:
            self.addParameter(QgsProcessingParameterFeatureSource(
                key, label, [typ], optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "ADDRESS_POINTS", "Address points (official 911 / NENA layer; empty = the ND E911 layer from the "
            "configured offline pack, else your state's layer or the USDOT National Address Database online)",
            [compat.SRC_ANY], optional=True))
        self.addParameter(QgsProcessingParameterBoolean(
            "ONLINE_ADDRESS_POINTS", "When ADDRESS_POINTS is empty and the pack has no ND E911 layer, look up "
            "address points online (your state layer, else the National Address Database; DAMIT_OFFLINE=1 "
            "or DAMIT_ADDRESS_POINTS_OFFLINE=1 turns this off)", True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "DOMAIN", "Routed domain polygon (receptors outside are flagged)",
            [compat.SRC_POLYGON], optional=True))
        self.addParameter(QgsProcessingParameterFile(
            "EXTRA_RUNS", "More runs (JSON list: scenario, model_dim, depth, velocity, ...)",
            behavior=compat.FILE_FILE, extension="json", optional=True))
        self.addParameter(QgsProcessingParameterFile(
            "DAM_JSON", "Dam record (JSON: dam_id = NID ID, nid_id, storage_acft, current_class, is_new, ...; a dam.json with "
            "nested \"fields\" is read as it is; left empty, the dam.json above the depth raster or the run watcher's "
            "dam_record_hazard.json is used when one is found)",
            behavior=compat.FILE_FILE, extension="json", optional=True))
        self.addParameter(QgsProcessingParameterFile(
            "CHARTS_JSON", "Extra digitized TM-11 charts (JSON)", behavior=compat.FILE_FILE,
            extension="json", optional=True))
        self.addParameter(QgsProcessingParameterFile(
            "RAIL_TRAINS_LOOKUP", "Rail trains per day lookup (CSV: field, value, trains_per_day, source[, ruling]; "
            "empty = the shipped default, BNSF KO 15/day; rows without a ruling are flagged)", behavior=compat.FILE_FILE,
            extension="csv", optional=True))
        self.addParameter(QgsProcessingParameterFeatureSource(
            "USA_STRUCTURES", "USA Structures building footprints (FEMA / ORNL; optional): each structure point is "
            "checked against them (inside / near / none, OCC_CLS vs the NSI occtype). Advisory: it feeds the "
            "engineer's review and never makes a structure habitable", [compat.SRC_POLYGON], optional=True))
        self.addParameter(QgsProcessingParameterNumber(
            "USA_TOLERANCE_M", "USA Structures: a point within this distance (m) of a footprint is 'near'",
            type=QgsProcessingParameterNumber.Double, defaultValue=12.0, minValue=0.0, maxValue=100.0))
        self.addParameter(QgsProcessingParameterFile(
            "HABITABLE_REVIEW", "Engineer's habitability review (habitable_review.json; empty = the one in the "
            "depth raster's folder or up to two folders above it). Written only by damit:reviewhabitable, never by "
            "this tool", behavior=compat.FILE_FILE, extension="json", optional=True))
        self.addParameter(QgsProcessingParameterEnum(
            "HABITABLE_RULE", "Which structures M6 and the class count as habitable", options=[
                "Hazard's rule so far (a structure with no type is presumed habitable)",
                "Only ND 911 address points and structures an engineer reviewed habitable"],
            defaultValue=0))
        self.addParameter(QgsProcessingParameterString("DAM_NAME", "Dam name", optional=True))
        self.addParameter(QgsProcessingParameterString(
            "SOURCE_LABEL", "Source of the rasters, for the depth-velocity chart title (e.g. DSS-WISE; empty = "
            "Runner for a 'Depth (Max).tif', Screener for a 'Screening Depth (Max).tif', else the depth "
            "raster's file name)", optional=True))
        self.addParameter(QgsProcessingParameterFolderDestination("OUTPUT", "Output folder"))
        self.addOutput(QgsProcessingOutputString("CLASS", "Suggested class (local label)"))
        self.addOutput(QgsProcessingOutputNumber("ORDINAL", "Suggested class (ordinal 0-4)"))
        self.addOutput(QgsProcessingOutputString("INCOMPLETE", "Layers not evaluated (empty when complete)"))
        self.addOutput(QgsProcessingOutputString(
            "TM11_INCOMPLETE", "TM-11 layers not evaluated (railroads left out; empty when complete)"))
        self.addOutput(QgsProcessingOutputFile("REPORT", "Run report (Markdown)"))
        self.addOutput(QgsProcessingOutputFile("GPKG", "Receptors by class (GeoPackage)"))

    # ------------------------------------------------------------------ config -----------
    def _config(self, cat, p, context):
        idx = self.parameterAsEnum(p, "PRESET", context)
        pid = ([None] + list(cat["presets"]))[idx]
        typed = (self.parameterAsString(p, "PRESET_ID", context) or "").strip()
        if typed:
            pid = C.canonical_preset(cat, typed)
            if pid is None:
                raise QgsProcessingException("Unknown preset ID {!r}. Known: {}{}".format(
                    typed, ", ".join(cat["presets"]), "".join(
                        "; {} = {}".format(a, t) for a, t in cat.get("preset_aliases", {}).items())))
        text = self.parameterAsString(p, "OVERRIDES", context).strip()
        try:
            overrides = json.loads(text) if text else {}
        except ValueError as e:
            raise QgsProcessingException("Parameter overrides are not valid JSON: {}".format(e))
        adv = self.parameterAsBool(p, "APPLY_ADVISORY", context)
        if pid:
            return C.preset_config(cat, pid, overrides=overrides, apply_advisory=adv)
        ms = _ids(self.parameterAsString(p, "METHODS", context))
        if not ms:
            raise QgsProcessingException("Custom mode: list the method IDs to run (METHODS).")
        sd = _ids(self.parameterAsString(p, "SCENARIOS", context))
        try:
            return C.custom_config(cat, ms, _ids(self.parameterAsString(p, "MODIFIERS", context)),
                                   [s for s in sd if s.startswith("S")],
                                   [s for s in sd if s.startswith("D")], overrides,
                                   apply_advisory=adv)
        except C.CatalogError as e:
            raise QgsProcessingException(str(e))

    # ---------------------------------------------------------------- receptors ---------
    def _receptors(self, sources, rs, crs, cfg, context, feedback, domain):
        g = cfg["general"]
        f2m = compat.feet_to_map_units(crs)
        if f2m is None:
            raise QgsProcessingException("The depth raster is in a geographic CRS; use a "
                                         "projected CRS (feet or metres).")
        edge, prad, step = g["edge_ring_ft"] * f2m, g["point_radius_ft"] * f2m, \
            g["line_step_ft"] * f2m
        out, geoms = [], {}
        self._xy = {}                      # structure rid -> (x, y) centroid in the raster CRS (USA Structures check)
        for key, kind, src in sources:
            xf = QgsCoordinateTransform(src.sourceCrs(), crs, context.transformContext())
            names = [f.name() for f in src.fields()]
            areas, lines, attrs = {}, {}, {}
            for feat in src.getFeatures(QgsFeatureRequest()):
                if feedback.isCanceled():
                    raise QgsProcessingException("Cancelled")
                gm = QgsGeometry(feat.geometry())
                if gm.isNull() or gm.isEmpty():
                    continue
                gm.transform(xf)
                rid = "{}:{}".format("address_point" if key == "ADDRESS_POINTS" else kind, feat.id())
                geoms[rid] = (key, feat.geometry(), feat.attributes(), names)
                attrs[rid] = dict(zip(names, feat.attributes()))
                a = attrs[rid]
                if domain is not None and not gm.intersects(domain):
                    a["in_domain"] = False
                gtype = int(getattr(gm.type(), "value", gm.type()))
                if gtype == 1:                       # line
                    dens = gm.densifyByDistance(step)
                    lines[rid] = [(v.x(), v.y()) for v in dens.vertices()]
                elif gtype == 0:                     # point
                    if gm.isMultipart() and len(gm.asMultiPoint()) != 1:
                        gm = gm.centroid()
                    pt = gm.centroid().asPoint()
                    wkb = gm.centroid().asWkb()
                    areas[rid] = (bytes(wkb), (pt.x(), pt.y()), None)
                else:
                    c = gm.centroid().asPoint()
                    areas[rid] = (bytes(gm.asWkb()), (c.x(), c.y()), None)
            hyd = {}
            if key == "ADDRESS_POINTS":
                # 0.4.2 review fix: an E911 point at a building that another structure layer already
                # holds is that building's 911 tag, not a second structure (DWR Hazard merges the two
                # sources within STRUCTURE_MERGE_DIST_FT, ADDRESS_SNAP_FT for a point placed at the
                # driveway / parcel). Only unmatched points stay structures of their own.
                merged = self._merge_address_points(areas, attrs, out, f2m, feedback)
                for rid in merged:
                    areas.pop(rid, None)
                    attrs.pop(rid, None)
                    geoms.pop(rid, None)       # written once, as the structure it tags
            if kind == "structure":
                self._xy.update({rid: v[1] for rid, v in areas.items()})
            if areas:
                hyd.update(S.sample_structures(areas, rs, edge, prad))
            if lines:
                hyd.update(S.sample_lines(lines, rs))
            for rid, a in attrs.items():
                r = R.from_attributes(rid, kind, a, hyd.get(rid))
                if a.get("in_domain") is False:
                    r["in_domain"] = False
                if key == "ADDRESS_POINTS":
                    r["lone_address"] = True
                    r["is_911"] = True
                out.append(r)
            feedback.pushInfo("{}: {} receptor(s) sampled".format(key.lower(), len(attrs)))
        return out, geoms

    def _online_address_points(self, dep_layer, context, feedback, sources, layers_info):
        """0.6.0: national address points (a state layer, else the USDOT NAD) for the depth raster's extent.
        A service that cannot be reached never fails the run; a county the NAD does not cover is warned."""
        try:
            lyr, note, res = AP.load_layer(dep_layer, context, log=feedback.pushInfo)
        except Exception as e:                   # noqa - never fail the run over an online lookup
            feedback.pushWarning("Address points: online lookup failed: {}".format(e))
            return
        for w in res.get("warnings") or []:
            feedback.pushWarning("Address points: " + w)
        st = res.get("status") or {}
        layers_info.append({"role": "address_points", "source": "{} {}".format(res.get("source") or "none",
                                                                              res.get("url") or ""),
                            "modified": None, "size": None,
                            "note": "{}; NAD county status: {}".format(note, st.get("status_name") or "unknown")})
        self._address_coverage = {"county": st.get("county"), "state": st.get("state"),
                                  "nad_status": st.get("status_name"), "in_nad": st.get("in_nad"),
                                  "source": res.get("source"), "url": res.get("url"),
                                  "points": lyr.featureCount() if lyr is not None else 0,
                                  "warnings": list(res.get("warnings") or [])}
        if lyr is None:
            feedback.pushInfo(note)
            return
        self._e911_layers.append(lyr)
        sources.append(("ADDRESS_POINTS", "structure", lyr))
        feedback.pushInfo(note)

    def _merge_address_points(self, areas, attrs, out, f2m, feedback):
        """Tag the structure receptors already in `out` with the E911 point at the same building.
        Returns the address-point rids that were merged (they are not added as structures)."""
        cand = [r for r in out if r.get("kind") == "structure" and r["id"] in self._xy]
        if not cand or not areas:
            if areas:
                feedback.pushInfo("address points: no other structure layer; each E911 point is a structure")
            return set()
        near_ft, snap_ft = ADDRESS_MERGE_FT, ADDRESS_SNAP_FT
        cell = snap_ft * f2m
        grid = {}
        for r in cand:
            x, y = self._xy[r["id"]]
            grid.setdefault((int(x // cell), int(y // cell)), []).append(r)
        pairs = []
        for rid, (_wkb, (x, y), _f) in areas.items():
            a = {str(k).lower(): v for k, v in attrs[rid].items()}
            placed = str(a.get("placement") or a.get("placed") or "").strip().lower()
            lim = (near_ft if placed in ("", "structure", "911 address point") else snap_ft) * f2m
            gx, gy = int(x // cell), int(y // cell)
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for r in grid.get((gx + dx, gy + dy), ()):
                        sx, sy = self._xy[r["id"]]
                        d = ((sx - x) ** 2 + (sy - y) ** 2) ** 0.5
                        if d <= lim:
                            pairs.append((d, rid, r))
        pairs.sort(key=lambda t: t[0])
        used_pt, used_st = set(), set()
        for _d, rid, r in pairs:
            if rid in used_pt or r["id"] in used_st:
                continue
            used_pt.add(rid)
            used_st.add(r["id"])
            a = {str(k).lower(): v for k, v in attrs[rid].items()}
            r["is_911"] = True
            r["address_point"] = rid
            for src, dst in (("site_nguid", "nguid"), ("nd_site_nguid", "nguid"), ("source", "address_source"),
                             ("placement", "placed")):
                if a.get(src) not in (None, "") and r.get(dst) in (None, ""):
                    r[dst] = a[src]
        feedback.pushInfo("address points: {} matched a structure already in the inventory (that structure "
                          "is now its 911 point), {} are structures of their own".format(
                              len(used_pt), len(areas) - len(used_pt)))
        return used_pt

    # ------------------------------------------------------------------- main -----------
    def checkParameterValues(self, parameters, context):
        # Processing (processing.run, Toolbox file-path inputs) loads the raster parameters as
        # QGIS layers while checking them, before processAlgorithm; QGIS then computes their
        # statistics. Check with GDAL PAM off too, so that load writes no <raster>.aux.xml beside
        # file-path inputs. The Hazard window (and Toolbox project-layer picks) pass layers already
        # open in the project; QGIS may still write sidecars for those outside this override.
        with S.no_pam():
            return super().checkParameterValues(parameters, context)

    def processAlgorithm(self, p, context, feedback):
        # The rasters are inputs from a model run (often a product-of-record folder): open them with
        # GDAL PAM off, so neither our reader nor QGIS (raster layer statistics) writes a
        # <raster>.aux.xml beside them. Outputs go to OUTPUT only.
        # Limits (not covered here; README "Outputs"): the DamIT Hazard window always passes
        # layers already loaded in the project (Toolbox project-layer dropdown too); QGIS writes
        # .tif.aux.xml just from loading/removing those layers, with no classify at all. A bare
        # qgis_process opens the rasters outside these two steps, so it still writes sidecars
        # unless GDAL_PAM_ENABLED=NO is in its environment (DamIT Crest sets it on its classify
        # call, qgis_run.classify_env).
        with S.no_pam():
            return self._process(p, context, feedback)

    def _reviews(self, p, context, run_specs, layers_info, feedback):
        """The engineer's habitability review (HABITABLE_REVIEW, else the one beside the depth raster): read only."""
        path = self.parameterAsFile(p, "HABITABLE_REVIEW", context)
        found = None
        if not path:
            path = found = habitable_review.find([run_specs[0].get("depth")] if run_specs[0].get("depth") else [])
        if not path:
            return {}, None
        reviews, probs = habitable_review.load(path)
        layers_info.append(_stat(path, "habitability review", "{} structure review(s){}".format(
            len(reviews), "; found automatically" if found else "")))
        for pr in probs:
            feedback.pushWarning("Habitability review: " + pr)
        if reviews:
            feedback.pushInfo("Habitability review {}: {} structure(s) reviewed.".format(path, len(reviews)))
        return reviews, path

    def _usa_check(self, usa_src, tol_m, recs, crs, context, feedback, layers_info, sample=None):
        """Check each structure point against the USA Structures footprints (advisory; fills usa_* on the receptors).
        sample = (raster paths, metres, cfg): 0.7.0 also samples the depth on the nearest footprint of a point that is
        not on one (within review_needed.OFFSET_SEARCH_M) into footprint_alt / footprint_offset_m."""
        if usa_src is None or not getattr(self, "_xy", None):
            return
        f2m = compat.feet_to_map_units(crs)
        unit_m = 0.3048 / f2m if f2m else 1.0              # metres per map unit
        xs = [v[0] for v in self._xy.values()]
        ys = [v[1] for v in self._xy.values()]
        pad = max(tol_m, review_needed.OFFSET_SEARCH_M) / unit_m + 5.0 / unit_m
        xf = QgsCoordinateTransform(crs, usa_src.sourceCrs(), context.transformContext())
        back = QgsCoordinateTransform(usa_src.sourceCrs(), crs, context.transformContext())
        from qgis.core import QgsRectangle
        rect = xf.transformBoundingBox(QgsRectangle(min(xs) - pad, min(ys) - pad, max(xs) + pad, max(ys) + pad))
        names = {n.lower(): n for n in usa_src.fields().names()}
        fps = []
        for feat in usa_src.getFeatures(QgsFeatureRequest().setFilterRect(rect)):
            if feedback.isCanceled():
                raise QgsProcessingException("Cancelled")
            gm = QgsGeometry(feat.geometry())
            if gm.isNull() or gm.isEmpty():
                continue
            gm.transform(back)
            parts = gm.asMultiPolygon() if gm.isMultipart() else [gm.asPolygon()]
            parts = [[[(q.x(), q.y()) for q in ring] for ring in part] for part in parts if part]
            if not parts:
                continue
            g = lambda k: feat[names[k]] if k in names else None            # noqa: E731
            fps.append(usa_structures.footprint(feat.id(), parts, g("occ_cls"), g("prim_occ"), g("build_id")))
        pts = {}
        for r in recs:
            if r["kind"] == "structure" and r["id"] in self._xy:
                x, y = self._xy[r["id"]]
                pts[r["id"]] = (x, y, R.nsi_class(r.get("occtype")))
        got = usa_structures.cross_check(pts, fps, tol_m, unit_m)
        by = {r["id"]: r for r in recs}
        for rid, e in got.items():
            by[rid].update(e)
        n_off = self._footprint_offsets(pts, fps, by, unit_m, sample, feedback)
        n = {k: sum(1 for e in got.values() if e["usa_struct_match"] == k) for k in ("inside", "near", "none")}
        n_diff = sum(1 for e in got.values() if e["usa_occ_check"] == "differs")
        feedback.pushInfo("USA Structures check ({} footprint(s) near the structures, {} m): {} inside, {} near, {} with "
                          "no footprint, {} occupancy class(es) differ from the NSI occtype; {} point(s) off their "
                          "footprint sampled on it.".format(
                              len(fps), tol_m, n["inside"], n["near"], n["none"], n_diff, n_off))
        if layers_info is not None:
            layers_info.append({"role": "usa structures", "source": usa_src.sourceName(), "modified": None, "size": None,
                                "note": "{} footprint(s) read, tolerance {} m: {} inside, {} near, {} none".format(
                                    len(fps), tol_m, n["inside"], n["near"], n["none"])})

    def _footprint_offsets(self, pts, fps, by, unit_m, sample, feedback):
        """0.7.0: for each structure point not inside a footprint, the nearest footprint within
        review_needed.OFFSET_SEARCH_M: sample the depth raster on it (footprint_alt) and keep the offset in metres.
        A sampling problem is a warning, never a failed run. Returns how many were sampled."""
        for r in by.values():
            r.pop("footprint_alt", None)
            r.pop("footprint_offset_m", None)
        if not sample or not fps:
            return 0
        paths, metres, cfg = sample
        radius = review_needed.OFFSET_SEARCH_M / unit_m
        index = usa_structures.build_index(fps, max(60.0 / unit_m, radius * 2))
        items, offs = {}, {}
        for rid, (x, y, _l) in pts.items():
            if by[rid].get("usa_struct_match") == "inside":
                continue
            kind, d, f = usa_structures.match_point(x, y, index, radius)
            if f is None or kind == "inside":
                continue
            rings = [[QgsPointXY(px, py) for px, py in ring] for ring in f["parts"][0]]
            geom = QgsGeometry.fromMultiPolygonXY([[[QgsPointXY(px, py) for px, py in ring] for ring in part]
                                                   for part in f["parts"]]) if len(f["parts"]) > 1 \
                else QgsGeometry.fromPolygonXY(rings)
            c = geom.centroid().asPoint()
            items[rid] = (bytes(geom.asWkb()), (c.x(), c.y()), None)
            offs[rid] = round(d * unit_m, 1)
        if not items:
            return 0
        try:
            g = cfg["general"]
            f2m = 0.3048 / unit_m
            rs = S.open_rasters(paths, metres=bool(metres))
            hyd = S.sample_structures(items, rs, g["edge_ring_ft"] * f2m, g["point_radius_ft"] * f2m)
        except Exception as e:                       # noqa: BLE001 - advisory; never fails the run
            feedback.pushWarning("Footprint offset check skipped: {}: {}".format(type(e).__name__, e))
            return 0
        for rid, h in hyd.items():
            by[rid]["footprint_alt"] = {k: h.get(k) for k in review_needed.HYD_KEYS if k in h}
            by[rid]["footprint_offset_m"] = offs.get(rid)
        return len(hyd)

    def _needs_review(self, res, cat, cfg, runs, charts, dam, layers_info, best, rule, usa_on, usa_tol, feedback):
        """0.7.0: res["needs_review"] (review_needed.collect) and, when footprint offsets are listed, the class with
        those structures scored on their footprints. Advisory; never changes the suggestion."""
        wet_min = float(cfg["general"].get("wet_min_depth_ft", 0.0))
        needs = review_needed.collect(list(best.values()), wet_min, usa_tol if usa_on else None)
        off = [e["id"] for e in needs if any(x["code"] == "footprint_offset" for x in e["reasons"])]
        alt_label = None
        if off:
            try:
                alt, n = review_needed.alt_runs(runs, off)
                ra = core.classify(cat, cfg, alt, dam=dict(dam or {}), charts=charts, layers=list(layers_info),
                                   habitable_rule=rule)
                if ra["suggested_class"] != res["suggested_class"]:
                    alt_label = ra["suggested_label"]
                    review_needed.mark_class_change(needs, res["suggested_label"], alt_label)
            except Exception as e:                   # noqa: BLE001 - advisory
                feedback.pushWarning("Footprint class check skipped: {}: {}".format(type(e).__name__, e))
        res["needs_review"] = needs
        res["needs_review_summary"] = review_needed.summary(needs)
        res["footprint_class"] = alt_label
        if needs:
            parts = ", ".join("{} {}".format(v, k.replace("_", " ")) for k, v in res["needs_review_summary"].items())
            msg = "{} receptor(s) need review ({}).".format(len(needs), parts)
            if alt_label:
                msg += " Scored on their building footprints, the class would be {} (now {}).".format(
                    alt_label, res["suggested_label"])
            msg += " Rule on them with damit:reviewhabitable (habitable, occupancy, vintage)."
            res["flags"].append({"level": "warning", "code": "receptors_need_review", "method": None, "scenario": None,
                                 "receptors": [e["id"] for e in needs], "message": msg})
            feedback.pushWarning(msg)

    def _habitability(self, res, cat, cfg, runs, charts, dam, layers_info, best, rule, rv_path, reviews, feedback):
        """res["habitability"]: the wet structures under the 911 / reviewed rule against the rule M6 follows, the review
        file used, and (when the two rules disagree) what the other rule would give. Never changes the suggestion."""
        wet_min = float(cfg["general"].get("wet_min_depth_ft", 0.0))
        t = habitability.tally(list(best.values()), cat["habitable_types"], wet_min)
        cmp = None
        if t["differs"] and not any(f["level"] == "error" for f in res["flags"] if f["code"] == "no_methods"):
            try:
                cmp = habitability.compare(cat, cfg, runs, charts, dam, layers_info, rule, res)
            except Exception as e:                                   # noqa: BLE001 - a comparison never fails the run
                feedback.pushWarning("Habitability rule comparison skipped: {}: {}".format(type(e).__name__, e))
        res["habitability"] = {"rule_applied": rule, "tally": t, "comparison": cmp, "review_file": rv_path,
                               "reviews_in_file": len(reviews)}
        msg = habitability.flag_text(t, cmp)
        if msg:
            res["flags"].append({"level": "warning", "code": "habitable_rule_differs", "message": msg, "method": "M6",
                                 "scenario": None, "receptors": []})

    def _dv_charts(self, chart_runs, charts, cat, cfg, dam, label, out_dir, feedback):
        """One habitable-structures depth-velocity chart (PNG + CSV) per run, in the output folder. A chart problem
        is a warning, never a failed classification."""
        out = []
        try:
            habitable_types, chart_for_type = dvchart.rules(cat)
            wet_min = float(cfg["general"].get("wet_min_depth_ft", 0.0))
            for i, spec, paths, recs in chart_runs:
                src, _kind = dvchart.detect_source(paths.get("depth"), label)
                multi = len(chart_runs) > 1
                stem = dvchart.CHART_NAME + ("_run{}{}".format(i + 1, "_" + spec["scenario"] if spec.get("scenario") else "")
                                             if multi else "")
                if not any(r["kind"] == "structure" for r in recs):
                    feedback.pushInfo("Depth-velocity chart ({}): no structures layer, no chart.".format(src))
                    continue
                if not paths.get("velocity"):
                    feedback.pushWarning("Depth-velocity chart ({}): no velocity raster given, so no chart "
                                         "(the chart needs peak velocity).".format(src))
                    continue
                meta = {"dam_id": dam.get("nid_id") or dam.get("dam_id"), "dam_name": dam.get("name"),
                        "source": src, "run_date": dvchart.run_date_of(paths.get("depth"))}
                c = dvchart.build(recs, charts, meta, out_dir, stem=stem, habitable_types=habitable_types,
                                  chart_for_type=chart_for_type, wet_min=wet_min, log=feedback.pushWarning)
                for k in ("png", "csv"):
                    if c.get(k):
                        c[k] = os.path.basename(c[k])
                out.append(c)
                feedback.pushInfo("Depth-velocity chart ({}): {}{}.".format(
                    src, c["text"], "" if c["status"] == "ok" else "; PNG not drawn"))
        except Exception as e:                                     # noqa: BLE001 - never fail the run for a chart
            feedback.pushWarning("Depth-velocity chart skipped: {}: {}".format(type(e).__name__, e))
        return out

    def _find_dam_record(self, p, context):
        """No DAM_JSON: the dam.json above the depth raster, else the run watcher's flat copy (engine/dam_record.py)."""
        lyr = self.parameterAsRasterLayer(p, "DEPTH", context)
        src = lyr.source() if lyr is not None else None
        if not src:
            return None, None
        return dam_record.discover([src])

    def _process(self, p, context, feedback):
        cat = _cat()
        self._ht = list(cat["habitable_types"])
        cfg = self._config(cat, p, context)
        out_dir = self.parameterAsString(p, "OUTPUT", context)
        os.makedirs(out_dir, exist_ok=True)
        dam = {}
        dam_path = self.parameterAsFile(p, "DAM_JSON", context)
        layers_info = []
        auto_kind = None
        if not dam_path:
            dam_path, auto_kind = self._find_dam_record(p, context)
            if not dam_path:
                layers_info.append({"role": "dam record search", "source": "(nothing found)", "modified": None,
                                    "size": None, "note": "DAM_JSON was empty; no dam.json above the depth raster and no run "
                                    "watcher copy for it"})
        if dam_path:
            try:
                dam, nested = dam_record.load(dam_path)
            except (OSError, ValueError) as e:
                if not auto_kind:
                    raise QgsProcessingException("Cannot read the dam record {}: {}".format(dam_path, e))
                feedback.pushWarning("Dam record {} was found but cannot be read ({}): not used.".format(dam_path, e))
                dam, dam_path = {}, None
        if dam_path:
            # NID dams only: the dam record needs its NID ID unless it is a new / proposed dam or a sample.
            nid_error, nid_warning, _nid = core.nid_rule(dam)
            if nid_error and auto_kind:
                # Nobody asked for this record: do not fail the run over it, say that it was left out.
                feedback.pushWarning("Dam record {} ({}) was found but not used: {}.".format(dam_path, auto_kind, nid_error))
                dam, dam_path = {}, None
        if dam_path:
            layers_info.append(_stat(dam_path, "dam record", "{}{}".format(
                "found automatically: " + auto_kind if auto_kind else "",
                "; nested fields read" if (not auto_kind and nested) else "")))
            if auto_kind:
                feedback.pushInfo("No DAM_JSON given: using the dam record found at {} ({}).".format(dam_path, auto_kind))
            if nid_error:
                raise QgsProcessingException(
                    nid_error + ". DamIT Hazard classifies NID dams: the dam record (DAM_JSON) needs "
                    "dam_id = its NID ID (or nid_id); only is_new / is_sample records may have none.")
            if nid_warning:
                feedback.pushWarning("NID ID: " + nid_warning)
        name = self.parameterAsString(p, "DAM_NAME", context)
        if name:
            dam["name"] = name
        charts_path = self.parameterAsFile(p, "CHARTS_JSON", context)
        charts = tm11.load(extra=charts_path or None)
        if charts_path:
            layers_info.append(_stat(charts_path, "extra charts"))
        sources = []
        self._e911_layers = []            # keep pack-backed layers alive for the run
        self._address_coverage = None     # 0.6.0: online address-point source and NAD county status
        for key, kind, _label, _t in LAYERS:
            src = self.parameterAsSource(p, key, context)
            if src is not None:
                sources.append((key, kind, src))
                lyr = self.parameterAsVectorLayer(p, key, context)
                layers_info.append(_stat(lyr.source() if lyr else key, key.lower(),
                                         "{} features".format(src.featureCount())))
        si = self.parameterAsEnum(p, "RUN_SCENARIO", context)
        scen = SCENARIO_IDS[si - 1] if si > 0 else ((cfg["scenarios"] or
                                                      cfg.get("scenarios_any_of") or [None])[0])
        dim = DIMS[self.parameterAsEnum(p, "MODEL_DIM", context)]
        metres = self.parameterAsBool(p, "METRES", context)
        tu = self.parameterAsEnum(p, "TERRAIN_UNITS", context)
        terrain_units = {0: "auto", 1: "m", 2: "ft", 3: "us_ft"}[int(tu)]
        terrain_layer = self.parameterAsRasterLayer(p, "TERRAIN", context)
        terrain_path = terrain_layer.source() if terrain_layer is not None else None
        main = {"scenario": scen, "model_dim": dim, "label": "main run", "metres": metres,
                "terrain": terrain_path, "terrain_units": terrain_units}
        dep_layer = self.parameterAsRasterLayer(p, "DEPTH", context)
        if dep_layer is None:
            raise QgsProcessingException("A maximum depth raster is required.")
        addr_src = self.parameterAsSource(p, "ADDRESS_POINTS", context)
        if addr_src is not None:
            sources.append(("ADDRESS_POINTS", "structure", addr_src))
            lyr = self.parameterAsVectorLayer(p, "ADDRESS_POINTS", context)
            note = "{} features".format(addr_src.featureCount())
            layers_info.append(_stat(lyr.source() if lyr else "ADDRESS_POINTS", "address_points", note))
            feedback.pushInfo(e911_pack.describe_source(lyr.source() if lyr else "ADDRESS_POINTS", "parameter"))
        else:
            pack_lyr, pack_note = e911_pack.load_e911_layer(dep_layer, context)
            if pack_lyr is not None:
                self._e911_layers.append(pack_lyr)
                sources.append(("ADDRESS_POINTS", "structure", pack_lyr))
                layers_info.append({"role": "address_points", "source": pack_note, "modified": None,
                                    "size": None, "note": "{} features".format(pack_lyr.featureCount())})
                feedback.pushInfo(e911_pack.describe_source(pack_note, "pack"))
            else:
                feedback.pushInfo(e911_pack.describe_source(pack_note, "none"))
                online = self.parameterAsBool(p, "ONLINE_ADDRESS_POINTS", context) and not any(
                    (os.environ.get(k) or "").strip().lower() in ("1", "true", "yes")
                    for k in ("DAMIT_OFFLINE", "DAMIT_ADDRESS_POINTS_OFFLINE"))
                if online:
                    self._online_address_points(dep_layer, context, feedback, sources, layers_info)
                else:
                    feedback.pushInfo("Address points: online lookup off (ONLINE_ADDRESS_POINTS, DAMIT_OFFLINE or "
                                      "DAMIT_ADDRESS_POINTS_OFFLINE)")
        if not sources:
            cov = self._address_coverage or {}
            raise QgsProcessingException("Give at least one receptor layer (structures, address points, roads, "
                                         "rail, facilities, lifelines or environment).{}".format(
                                             " " + " ".join(cov["warnings"]) if cov.get("warnings") else ""))
        for key, role, _label, _opt in RASTERS:
            lyr = self.parameterAsRasterLayer(p, key, context)
            if lyr is not None:
                main[role] = lyr.source()
        run_specs = [main]
        extra = self.parameterAsFile(p, "EXTRA_RUNS", context)
        if extra:
            with open(extra, encoding="utf-8") as f:
                more = json.load(f)
            base = os.path.dirname(extra)
            for spec in more if isinstance(more, list) else more.get("runs", []):
                spec = dict(spec)
                for _k, role, _l, _o in RASTERS:
                    if spec.get(role) and not os.path.isabs(spec[role]):
                        spec[role] = os.path.join(base, spec[role])
                if spec.get("terrain") and not os.path.isabs(spec["terrain"]):
                    spec["terrain"] = os.path.join(base, spec["terrain"])
                run_specs.append(spec)
            layers_info.append(_stat(extra, "extra runs"))
        trains_path = self.parameterAsFile(p, "RAIL_TRAINS_LOOKUP", context)
        try:
            trains_rows, self._trains_where = rail_lookup.rows_for(trains_path or None)
        except (OSError, ValueError) as e:
            raise QgsProcessingException(str(e))
        layers_info.append(_stat(trains_path or rail_lookup.DEFAULT_FILE, "rail trains lookup",
                                 "{} row(s), {}".format(len(trains_rows), self._trains_where)))
        dom_src = self.parameterAsSource(p, "DOMAIN", context)
        self._domain_src = dom_src
        self._domain_on = dom_src is not None
        reviews, rv_path = self._reviews(p, context, run_specs, layers_info, feedback)
        usa_src = self.parameterAsSource(p, "USA_STRUCTURES", context)
        usa_tol = self.parameterAsDouble(p, "USA_TOLERANCE_M", context)
        rule = (core.RULE_LEGACY, core.RULE_REVIEWED)[self.parameterAsEnum(p, "HABITABLE_RULE", context)]
        runs, geoms, best, chart_runs = [], {}, {}, []
        sampled, from_cache = self._load_or_sample(
            run_specs, sources, reviews, rv_path, usa_src, usa_tol, trains_rows,
            trains_path, extra, metres, terrain_path, terrain_units, cfg, out_dir,
            layers_info, context, feedback)
        for i, item in enumerate(sampled):
            spec, paths, policy, recs, g = (item["spec"], item["paths"], item["policy"],
                                            item["recs"], item["geoms"])
            if from_cache:
                self._xy = dict(item.get("xy") or {})
                habitable_review.apply(recs, reviews)
                self._usa_check(usa_src, usa_tol, recs, QgsRasterLayer(paths["depth"], "depth").crs(),
                                context, feedback, layers_info if i == 0 else None,
                                sample=(paths, spec.get("metres", metres), cfg))
                self._note_trains(feedback, recs, rail_lookup.apply(recs, trains_rows))
            geoms.update(g)
            R.merge_best(best, recs)        # 0.9.1 (#292): a None-depth record no longer trips the deeper-run compare
            chart_runs.append((i, spec, paths, recs))
            runs.append({"scenario": spec.get("scenario"), "model_dim": spec.get("model_dim"),
                         "label": spec.get("label") or "run {}".format(i + 1),
                         "breach_location": spec.get("breach_location"),
                         "receptors": recs,
                         "nodata_sampling": policy})
            feedback.setProgress(10 + 60.0 * (i + 1) / max(len(sampled), 1))
        evaluated = incomplete.evaluated_from_layers(k for k, _kind, _src in sources)
        failed = sum(1 for recs in (item["recs"] for item in sampled)
                     for r in recs if r.get("eval_failed") or r.get("sampling") == "failed")
        res = core.classify(cat, cfg, runs, dam=dam, charts=charts, layers=layers_info, habitable_rule=rule,
                            evaluated=evaluated, structs_failed=failed)
        self._habitability(res, cat, cfg, runs, charts, dam, layers_info, best, rule, rv_path, reviews, feedback)
        self._needs_review(res, cat, cfg, runs, charts, dam, layers_info, best, rule, usa_src is not None, usa_tol,
                           feedback)
        judgment.apply(res, cat, cfg, runs, dam=dam, charts=charts, habitable_rule=rule)
        prev = history.read_snapshot(out_dir)
        snap = history.make_snapshot(res)
        lines, rows = history.diff(prev, snap)
        res["last_run"] = {"lines": lines, "rows": rows, "previous": prev}
        cov = getattr(self, "_address_coverage", None)
        if cov:
            res["address_points"] = cov
            if cov.get("in_nad") is False and not cov.get("points"):
                res["flags"].append({"level": "warning", "code": "address_points_no_coverage", "method": None,
                                     "scenario": None, "receptors": [],
                                     "message": "No address points: {}, {} is not covered by the National Address "
                                                "Database ({}). Absence of address points here is missing data, not "
                                                "absence of homes; give ADDRESS_POINTS from the county or state 911 "
                                                "office.".format(cov.get("county") or "the county", cov.get("state") or "?",
                                                                 cov.get("nad_status") or "status unknown")})
        res["dv_charts"] = self._dv_charts(chart_runs, charts, cat, cfg, dam,
                                           self.parameterAsString(p, "SOURCE_LABEL", context), out_dir, feedback)
        # reports
        title = "DamIT Hazard run report" + (" - " + dam["name"] if dam.get("name") else "")
        md = os.path.join(out_dir, "damit_hazard_report.md")
        _atomic_write(md, report.markdown(res, cat, title))
        _atomic_write(os.path.join(out_dir, "damit_hazard_report.html"),
                      report.html_report(res, cat, title, base_dir=out_dir))
        _atomic_write(os.path.join(out_dir, "damit_hazard_report.json"), report.as_json(res))
        history.write_snapshot(out_dir, snap)
        gpkg = os.path.join(out_dir, "damit_hazard_receptors.gpkg")
        written = self._write_gpkg(gpkg, sources, geoms, best, res, context)
        labels = cfg["labels"]
        for key, kind, _s in sources:
            if key in written and context.project() is not None:
                uri = "{}|layername={}".format(gpkg, key.lower())
                det = context.LayerDetails("DamIT " + key.lower(), context.project(), key.lower())
                post = _Style(labels)
                _Style.instances.append(post)
                det.setPostProcessor(post)
                context.addLayerToLoadOnCompletion(uri, det)
        shown = res.get("suggested_label_marked") or res["suggested_label"]
        feedback.pushInfo("Suggested class: {} ({})".format(shown, res["generic_label"]))
        if res.get("incomplete_note"):
            feedback.pushWarning(res["incomplete_note"])
        for j in res.get("judgment") or []:
            if j.get("message"):
                feedback.pushInfo(j["message"])
        for line in (res.get("last_run") or {}).get("lines") or []:
            feedback.pushInfo(line)
        if (res.get("last_run") or {}).get("rows"):
            feedback.pushWarning("Compared with the last run: DIFFERENT ({})".format(
                "; ".join(r[0] for r in res["last_run"]["rows"])))
        for h in res["driving"][:10]:
            feedback.pushInfo("  {} {}: {} [{}]".format(h["method"], labels.get(h["class"]),
                                                        h["reason"], ", ".join(h["receptors"][:5])))
        for fl in res["flags"]:
            if fl["level"] in ("error", "warning"):
                feedback.pushWarning("{} {}: {}{}".format(
                    fl["level"].upper(), fl.get("method") or "", fl["message"],
                    " ({} receptor(s))".format(len(fl["receptors"])) if fl["receptors"] else ""))
        feedback.pushInfo(cat["disclaimer"])
        return {"CLASS": res["suggested_label"], "ORDINAL": res["suggested_class"],
                "INCOMPLETE": incomplete.incomplete_text(res.get("incomplete")),
                "TM11_INCOMPLETE": incomplete.incomplete_text(res.get("tm11_incomplete")),
                "REPORT": md, "GPKG": gpkg, "OUTPUT": out_dir}


    def _eval_key_parts(self, run_specs, sources, metres, terrain_path, terrain_units, cfg,
                        out_dir, extra, trains_path, layers_info, domain_on):
        g = cfg.get("general") or {}
        rasters = []
        paths = []
        for spec in run_specs:
            roles = {}
            for _k, role, _l, _o in RASTERS:
                pth = spec.get(role)
                roles[role] = evalcache.file_sig(pth)
                if pth:
                    paths.append(os.path.normcase(os.path.abspath(str(pth))))
            tpath = spec.get("terrain") or terrain_path
            roles["terrain"] = evalcache.file_sig(tpath)
            if tpath:
                paths.append(os.path.normcase(os.path.abspath(str(tpath))))
            rasters.append({"label": spec.get("label") or spec.get("scenario"),
                            "scenario": spec.get("scenario"), "model_dim": spec.get("model_dim"),
                            "metres": bool(spec.get("metres", metres)),
                            "terrain_units": spec.get("terrain_units") or terrain_units,
                            "files": roles})
        layers = []
        for row in layers_info:
            if not isinstance(row, dict):
                continue
            if row.get("role") in ("dam record", "extra charts", "extra runs", "rail trains lookup",
                                   "habitable review"):
                continue
            layers.append({"role": row.get("role"), "source": row.get("source"),
                           "size": row.get("size"), "modified": row.get("modified"),
                           "note": row.get("note")})
        return {
            "version": 1,
            "rasters": rasters,
            "layers": layers,
            "sampling": {k: g.get(k) for k in ("edge_ring_ft", "point_radius_ft", "line_step_ft")},
            "metres": bool(metres),
            "terrain": evalcache.file_sig(terrain_path),
            "terrain_units": terrain_units,
            "domain": bool(domain_on),
            "extra": evalcache.file_sig(extra),
            "out": os.path.normcase(os.path.abspath(out_dir or "")),
        }, paths

    def _load_or_sample(self, run_specs, sources, reviews, rv_path, usa_src, usa_tol, trains_rows,
                        trains_path, extra, metres, terrain_path, terrain_units, cfg, out_dir,
                        layers_info, context, feedback):
        """Sample every run, or reuse a saved evaluation when the key still matches.

        A cache hit returns receptors as they were just after sampling and address-point
        merge; the caller applies reviews, the USA Structures check and the rail lookup.
        A miss or a cache that cannot be kept never fails the run.
        """
        parts, raster_paths = self._eval_key_parts(
            run_specs, sources, metres, terrain_path, terrain_units, cfg, out_dir, extra,
            trains_path, layers_info, self._domain_on)
        key = evalcache.evaluation_key(parts)
        version = evalcache.plugin_version()
        state, when, why = evalcache.load(out_dir, key, version)
        if state and evalcache.files_exist(state):
            sampled = []
            for item in state.get("sampled") or []:
                recs = item.get("recs") or []
                geoms = evalcache.unpack_geoms(item.get("geoms") or {})
                sampled.append({"spec": item.get("spec") or {}, "paths": item.get("paths") or {},
                                "policy": item.get("policy") or {}, "recs": recs, "geoms": geoms,
                                "xy": item.get("xy") or {}})
            if sampled:
                for i, item in enumerate(sampled):
                    spec, paths = item.get("spec") or {}, item.get("paths") or {}
                    for role, path in paths.items():
                        if path:
                            layers_info.append(_stat(path, "{} ({})".format(
                                role, spec.get("scenario") or "run {}".format(i + 1))))
                    tpath = (spec.get("terrain") or (item.get("policy") or {}).get("terrain"))
                    if tpath:
                        layers_info.append(_stat(tpath, "terrain ({})".format(
                            spec.get("scenario") or "run {}".format(i + 1)), "from saved evaluation"))
                feedback.pushInfo("Reusing the evaluation saved on {} (same rasters, receptor "
                                  "layers and sampling settings).".format(when))
                return sampled, True
            why = why or "saved evaluation had no sampled runs"
        if why:
            feedback.pushInfo("The evaluation saved by an earlier session is not used: {}".format(why))
        sampled = self._sample_runs(run_specs, sources, metres, terrain_path, terrain_units,
                                    cfg, layers_info, context, feedback)
        packed = []
        for item in sampled:
            packed.append({"spec": item["spec"], "paths": item["paths"], "policy": item["policy"],
                           "recs": item["recs"], "geoms": evalcache.pack_geoms(item["geoms"]),
                           "xy": item.get("xy") or {}})
        path, info = evalcache.save(out_dir, key, {"sampled": packed, "raster_paths": raster_paths},
                                    when=__import__("datetime").datetime.now().isoformat(timespec="seconds"),
                                    version=version)
        if path:
            feedback.pushInfo("Evaluation saved for the next QGIS session ({:.1f} KB): {}".format(
                info / 1024.0, os.path.relpath(path, out_dir)))
        else:
            feedback.pushInfo("The evaluation could not be kept on disk ({}); the next classify "
                              "run will sample again.".format(info))
        # apply reviews / USA / rail on a fresh sample (same as before the cache)
        for i, item in enumerate(sampled):
            recs = item["recs"]
            self._xy = dict(item.get("xy") or {})
            habitable_review.apply(recs, reviews)
            crs = QgsRasterLayer(item["paths"]["depth"], "depth").crs()
            self._usa_check(usa_src, usa_tol, recs, crs, context, feedback, layers_info if i == 0 else None,
                            sample=(item["paths"], item["spec"].get("metres", metres), cfg))
            self._note_trains(feedback, recs, rail_lookup.apply(recs, trains_rows))
        return sampled, False

    def _note_trains(self, feedback, recs, filled):
        if not filled:
            return
        unruled = sum(1 for r in recs if r.get("trains_needs_ruling"))
        feedback.pushInfo("{} rail receptor(s) took trains per day from the rail trains lookup ({})".format(
            filled, self._trains_where))
        if unruled:
            feedback.pushWarning("{} of them from rows without a ruling: {}".format(unruled, rail_lookup.RULING_NOTE))

    def _sample_runs(self, run_specs, sources, metres, terrain_path, terrain_units, cfg,
                     layers_info, context, feedback):
        """The expensive stage: open rasters, sample receptors, merge address points."""
        sampled = []
        for i, spec in enumerate(run_specs):
            paths = {role: spec.get(role) for _k, role, _l, _o in RASTERS}
            if not paths.get("depth"):
                raise QgsProcessingException("run {} has no depth raster".format(i + 1))
            for role, path in paths.items():
                if path:
                    layers_info.append(_stat(path, "{} ({})".format(role, spec.get("scenario")
                                                                    or "run {}".format(i + 1))))
            crs = QgsRasterLayer(paths["depth"], "depth").crs()
            domain = None
            dom_src = self._domain_src
            if dom_src is not None:
                xf = QgsCoordinateTransform(dom_src.sourceCrs(), crs, context.transformContext())
                parts = []
                for feat in dom_src.getFeatures():
                    gg = QgsGeometry(feat.geometry())
                    gg.transform(xf)
                    parts.append(gg)
                domain = QgsGeometry.unaryUnion(parts) if parts else None
            rs = S.open_rasters(paths, metres=bool(spec.get("metres", metres)))
            tpath = spec.get("terrain") or terrain_path
            tunits = spec.get("terrain_units") or terrain_units
            tnote = "given"
            if not tpath:
                tpath, discovered_u, tnote = S.discover_run_terrain(paths.get("depth"))
                if tpath and (not tunits or tunits == "auto"):
                    tunits = discovered_u or "auto"
            if tpath:
                ter, how = S.open_terrain(tpath, z_units=tunits or "auto",
                                          depth=rs.get("depth"), wse=rs.get("wse"))
                if ter is not None:
                    rs["terrain"] = ter
                    layers_info.append(_stat(tpath, "terrain ({})".format(
                        spec.get("scenario") or "run {}".format(i + 1)), how or tnote))
                else:
                    layers_info.append(_stat(tpath, "terrain (unused)",
                                             how or tnote or "could not resolve elevation units"))
                    feedback.pushInfo("Terrain not used for NoData depth: {}".format(how))
            policy = S.nodata_policy(rs["depth"])
            policy["terrain"] = tpath
            policy["terrain_z_how"] = (getattr(rs.get("terrain"), "z_how", None)
                                       if rs.get("terrain") is not None else None)
            feedback.pushInfo("Run {} ({}, {}): sampling".format(
                i + 1, spec.get("scenario") or "?", spec.get("model_dim") or "?"))
            recs, g = self._receptors(sources, rs, crs, cfg, context, feedback, domain)
            sampled.append({"spec": spec, "paths": paths, "policy": policy, "recs": recs,
                            "geoms": g, "xy": dict(getattr(self, "_xy", {}) or {})})
        return sampled

    def _write_gpkg(self, gpkg, sources, geoms, best, res, context):

        fields = QgsFields()
        for n, t in (("rid", compat.FT_STRING), ("src_fid", compat.FT_INT),
                     ("kind", compat.FT_STRING), ("type", compat.FT_STRING),
                     ("class", compat.FT_INT), ("label", compat.FT_STRING),
                     ("adv_class", compat.FT_INT), ("methods", compat.FT_STRING),
                     ("depth_ft", compat.FT_DOUBLE), ("vel_fps", compat.FT_DOUBLE),
                     ("dv_ft2s", compat.FT_DOUBLE), ("rise_ft", compat.FT_DOUBLE),
                     ("ground_ft", compat.FT_DOUBLE), ("neighbour_wse_ft", compat.FT_DOUBLE),
                     ("ground_source", compat.FT_STRING),
                     ("flags", compat.FT_STRING), ("sampling", compat.FT_STRING),
                     ("nodata_path", compat.FT_STRING),
                     ("occtype", compat.FT_STRING), ("suggested_type", compat.FT_STRING),
                     ("struct_key", compat.FT_STRING), ("is_911", compat.FT_INT),
                     ("reviewed_habitable", compat.FT_INT), ("habitable_status", compat.FT_STRING),
                     ("habitable_basis", compat.FT_STRING), ("usa_struct_match", compat.FT_STRING),
                     ("usa_struct_dist_m", compat.FT_DOUBLE), ("usa_struct_id", compat.FT_STRING),
                     ("usa_occ_cls", compat.FT_STRING), ("usa_prim_occ", compat.FT_STRING),
                     ("usa_occ_check", compat.FT_STRING), ("footprint_offset_m", compat.FT_DOUBLE),
                     ("footprint_depth_ft", compat.FT_DOUBLE), ("occupancy", compat.FT_STRING),
                     ("vintage", compat.FT_STRING), ("needs_review", compat.FT_STRING)):
            fields.append(QgsField(n, t))
        labels = res["config"]["labels"]
        review = {e["id"]: ",".join(x["code"] for x in e["reasons"]) for e in res.get("needs_review") or []}
        written, first = set(), True
        for key, kind, src in sources:
            wkb = src.wkbType()
            from qgis.core import QgsWkbTypes
            mem = QgsVectorLayer("{}?crs={}".format(QgsWkbTypes.displayString(wkb),
                                                    src.sourceCrs().authid()), key, "memory")
            prov = mem.dataProvider()
            prov.addAttributes(fields.toList())
            mem.updateFields()
            feats = []
            for rid, (k, geom, _a, _n) in geoms.items():
                if k != key:
                    continue
                r = best.get(rid, {})
                pr = res["per_receptor"].get(rid, {})
                cls = pr.get("rule") if pr.get("rule") is not None else -1
                hstat, hbasis = (core.reviewed_status(r, self._ht)
                                 if kind == "structure" and r else ("", ""))
                f = QgsFeature(mem.fields())
                f.setGeometry(geom)
                f.setAttributes([rid, int(rid.split(":")[1]), kind, r.get("type"), cls,
                                 labels.get(cls, "No hit"), pr.get("advisory"),
                                 ",".join(sorted(pr.get("methods", []))), r.get("depth_ft"),
                                 r.get("velocity_fps"), r.get("dv_ft2s"), r.get("rise_ft"),
                                 r.get("ground_ft"), r.get("neighbour_wse_ft"),
                                 r.get("ground_source"),
                                 ",".join(sorted(set(res["receptor_flags"].get(rid, [])))),
                                 r.get("sampling"), r.get("nodata_path"),
                                 r.get("occtype"), r.get("suggested_type"), r.get("struct_key"),
                                 None if r.get("is_911") is None else int(bool(r.get("is_911"))),
                                 None if r.get("reviewed_habitable") is None else int(bool(r["reviewed_habitable"])),
                                 hstat, hbasis, r.get("usa_struct_match"), r.get("usa_struct_dist_m"),
                                 r.get("usa_struct_id"), r.get("usa_occ_cls"), r.get("usa_prim_occ"),
                                 r.get("usa_occ_check"), r.get("footprint_offset_m"),
                                 (r.get("footprint_alt") or {}).get("depth_ft"), r.get("occupancy"),
                                 r.get("vintage"), review.get(rid)])
                feats.append(f)
            prov.addFeatures(feats)
            opts = QgsVectorFileWriter.SaveVectorOptions()
            opts.driverName = "GPKG"
            opts.layerName = key.lower()
            opts.actionOnExistingFile = compat.OVERWRITE_FILE if first else compat.OVERWRITE_LAYER
            err = QgsVectorFileWriter.writeAsVectorFormatV3(mem, gpkg, context.transformContext(),
                                                            opts)
            if err[0] != compat.WRITER_NO_ERROR:
                raise QgsProcessingException("Writing {}: {}".format(gpkg, err[1]))
            first = False
            written.add(key)
        return written
