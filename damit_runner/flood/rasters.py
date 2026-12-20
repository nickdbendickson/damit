"""GDAL / OGR input and output for the DamIT flood models.

Every read happens with GDAL_PAM_ENABLED=NO (no .aux.xml is ever written beside a source raster) and every write
goes to a new file in a folder the caller owns. The model grid is metric: the DEM's own CRS when it is projected
in metres, else the UTM zone of the dam's longitude (NAD83 / UTM in zones 1 - 23, WGS 84 / UTM elsewhere; utm_epsg)."""
import contextlib
import json
import math
import os
import warnings

import numpy as np

from ..compat.gdalsafe import gdal_exceptions
from .geom import Grid, NODATA


def _gdal():
    """(gdal, ogr, osr). audit L-1 (2026-11-20): no gdal.UseExceptions() here any more. It is process-wide in the
    GDAL bindings QGIS ships and was never switched back, so the first DamIT flood read changed GDAL for QGIS and
    every other plugin. The functions below that call GDAL run under gdal_exceptions() instead (exceptions on for
    that call only, the previous mode put back afterwards), so a failed GDAL call still raises RuntimeError in them."""
    from osgeo import gdal, ogr, osr      # GDAL ships with QGIS
    return gdal, ogr, osr


@contextlib.contextmanager
def pam_off():
    gdal, _, _ = _gdal()
    old = gdal.GetConfigOption("GDAL_PAM_ENABLED")
    gdal.SetConfigOption("GDAL_PAM_ENABLED", "NO")
    try:
        yield
    finally:
        gdal.SetConfigOption("GDAL_PAM_ENABLED", old)


@gdal_exceptions()
def srs_from(text):
    _, _, osr = _gdal()
    s = osr.SpatialReference()
    s.SetFromUserInput(str(text))
    s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    return s


NAD83_UTM_ZONES = (1, 23)        # EPSG:26901 - 26923 are NAD83 / UTM; 26929 - 26998 are NAD83 State Plane zones


def utm_epsg(lon, lat):
    """The EPSG code of the UTM zone for a dam point: NAD83 / UTM north (26901 - 26923) for zones 1 - 23, WGS 84 /
    UTM north (32601 - 32660) for the other northern zones (Guam and Saipan are zone 55, the western Aleutians
    59 - 60), WGS 84 / UTM south (32701 - 32760) in the southern hemisphere (American Samoa).

    0.33.1 (audit 2026-12-19, #287): 26900 + zone was used for every northern zone, which for a zone over 23 is a
    NAD83 State Plane zone of an unrelated state (Guam -> EPSG:26955) or an unassigned code (26924 - 26928). The
    same rule as core/gdal_io.utm_epsg."""
    lon, lat = float(lon), float(lat)
    if not (math.isfinite(lon) and math.isfinite(lat)):
        raise ValueError("the dam point must be finite longitude / latitude (got {}, {})".format(lon, lat))
    zone = int(math.floor((lon + 180.0) / 6.0)) + 1
    zone = min(60, max(1, zone))                                 # lon = 180 is zone 60, not 61
    if lat < 0:
        return 32700 + zone
    if NAD83_UTM_ZONES[0] <= zone <= NAD83_UTM_ZONES[1]:
        return 26900 + zone
    return 32600 + zone


def utm_wkt(lon, lat):
    return srs_from("EPSG:{}".format(utm_epsg(lon, lat))).ExportToWkt()


@gdal_exceptions()
def dem_info(path):
    """{'wkt', 'bounds', 'cell', 'metric', 'z_unit', 'size'} of a DEM, read with PAM off."""
    gdal, _, osr = _gdal()
    with pam_off():
        ds = gdal.OpenEx(path, gdal.OF_RASTER | gdal.OF_READONLY)
        if ds is None:
            raise IOError("cannot open the DEM {}".format(path))
        gt = ds.GetGeoTransform()
        wkt = ds.GetProjection()
        band = ds.GetRasterBand(1)
        unit = (band.GetUnitType() or "").strip().lower()
        vert = ""
        if not unit:
            from ..core import dem_zunit as ZU
            vert = ZU.vertical_unit(ds) or ""
        md = ds.GetMetadata() or {}
        files = list(ds.GetFileList() or []) or [path]
        nx, ny = ds.RasterXSize, ds.RasterYSize
        ds = None
    s = srs_from(wkt) if wkt else None
    metric = bool(s is not None and s.IsProjected() and abs(s.GetLinearUnits() - 1.0) < 1e-9)
    # Projected in a non-metre (feet) horizontal unit: a tell that a DEM was reprojected,
    # used to distrust a weak '3DEP in the name' metres cue (see infer_3dep_metres). A
    # geographic CRS (degrees) is not projected, so it is not flagged.
    xy_projected_nonmetre = bool(s is not None and s.IsProjected() and not metric)
    xs = (gt[0], gt[0] + nx * gt[1])
    ys = (gt[3], gt[3] + ny * gt[5])
    return {"wkt": wkt, "bounds": (min(xs), min(ys), max(xs), max(ys)), "cell": abs(gt[1]), "metric": metric,
            "z_unit": unit, "z_vert": vert, "size": (nx, ny), "path": path,
            "files": files, "z_source": (md.get("SOURCE") or "").strip(),
            "z_source_units": (md.get("UNITS") or "").strip(),
            "xy_projected_nonmetre": xy_projected_nonmetre}


def model_wkt(dem_path, lonlat):
    info = dem_info(dem_path)
    if info["metric"]:
        return info["wkt"]
    return utm_wkt(*lonlat)


class DemZError(ValueError):
    """The DEM records no elevation unit that can be trusted. Reading it as metres publishes a depth of 0."""


def _mentions_3dep(info):
    """True when the DEM's path or any of its file names contains '3dep'."""
    path = str((info or {}).get("path") or "")
    files = list((info or {}).get("files") or []) or ([path] if path else [])
    names = [os.path.basename(f) for f in files if f]
    return "3dep" in " ".join([path] + names).lower()


def infer_3dep_metres(info):
    """Why this DEM should be read as metres because it is USGS 3DEP, or None.

    Used only when no band unit or vertical CRS is recorded. The trusted cues are the
    Download DEM SOURCE tag (kept after a rename that drops the sibling facts file) and
    USGS_* file names (Finder's rule: every 3DEP product is metres). '3dep' merely
    appearing in the path/name is a WEAK cue: it is logged (z_how) and warned about but
    still assumed metres for a plain clip, EXCEPT that it is refused when the DEM's
    horizontal CRS is projected in feet -- a tell the tile was reprojected and its
    vertical unit can no longer be assumed (a 3DEP tile reprojected to feet keeps the
    word in its name). An explicit Z_UNITS / DEM_Z setting is never overridden, and a
    unit-less DEM with no 3DEP cue is still refused (a feet DEM must not be read as
    metres).
    """
    from ..core import dem_zunit as ZU
    source = str((info or {}).get("z_source") or "")
    units = str((info or {}).get("z_source_units") or "")
    path = str((info or {}).get("path") or "")
    files = list((info or {}).get("files") or []) or ([path] if path else [])
    names = [os.path.basename(f) for f in files if f]
    if source.startswith("USGS 3DEP"):
        if not units or ZU.unit_choice(units) == ZU.METERS:
            extra = " (units {})".format(units) if units else ""
            return ("assumed metres: USGS 3DEP source in the file{}; no band unit or vertical "
                    "CRS was recorded".format(extra))
    real = [n for n in names if n and not n.lower().endswith((".vrt", ".aux.xml", ".ovr", ".xml"))]
    if real and all(n.upper().startswith("USGS_") for n in real):
        return "assumed metres: USGS 3DEP files (every file named USGS_*); no band unit or vertical CRS was recorded"
    if _mentions_3dep(info):
        if (info or {}).get("xy_projected_nonmetre"):
            return None     # projected in feet -> reprojected tile, do not guess; refuse below
        warnings.warn(
            "assuming metres from '3DEP' in the DEM file name alone -- there is no band "
            "unit, vertical CRS or 3DEP provenance tag to confirm it. A 3DEP tile "
            "reprojected to feet keeps the word in its name; set Z_UNITS to be sure.",
            stacklevel=2)
        return ("assumed metres (WEAK): '3DEP' in the file name only; no band unit, vertical "
                "CRS or provenance tag -- verify the DEM is metres, not feet")
    return None


def resolve_z(info, z_units="auto"):
    """(metres per DEM elevation unit, how it was decided). See z_scale."""
    from ..core import dem_zunit as ZU
    info = info or {}
    u = (z_units or "auto").strip().lower()
    if u != "auto":
        choice = ZU.US_FEET if u == "us_feet" else ZU.unit_choice(u)
        if not choice:
            raise DemZError("Z_UNITS {!r} is not metres, feet, or US survey feet".format(z_units))
        how = "{} (chosen)".format(ZU.NAMES[choice])
        info["z_how"], info["z_to_m"] = how, ZU.TO_M[choice]
        return ZU.TO_M[choice], how
    raw = (info.get("z_unit") or "").strip()
    if raw:
        choice = ZU.unit_choice(raw)
        if not choice:
            raise DemZError("the DEM's band unit {!r} is not feet or metres. Set Z_UNITS to "
                            "m, ft, or us_ft.".format(raw))
        how = "detected: raster unit '{}'".format(raw)
        info["z_how"], info["z_to_m"] = how, ZU.TO_M[choice]
        return ZU.TO_M[choice], how
    choice = info.get("z_vert") or ""
    if choice in ZU.TO_M:
        how = "detected: vertical CRS in {}".format(ZU.NAMES[choice])
        info["z_how"], info["z_to_m"] = how, ZU.TO_M[choice]
        return ZU.TO_M[choice], how
    assumed = infer_3dep_metres(info)
    if assumed:
        info["z_how"], info["z_to_m"] = assumed, 1.0
        return 1.0, assumed
    extra = ""
    if info.get("xy_projected_nonmetre") and _mentions_3dep(info):
        extra = (" The file name mentions 3DEP, but its horizontal CRS is projected in feet, "
                 "so the tile was reprojected and its elevation unit was not assumed.")
    raise DemZError("no elevation unit is recorded on the DEM (no band unit, no vertical CRS, "
                    "not a USGS 3DEP file). Set Z_UNITS to m, ft, or us_ft. A blank unit is not "
                    "read as metres." + extra)


def z_scale(info, z_units="auto"):
    """Metres per DEM elevation unit.

    z_units 'm' / 'ft' / 'us_ft' (and the other names dem_zunit.unit_choice accepts), or 'auto'
    from the band unit, else a compound CRS vertical unit, else metres when the file is USGS
    3DEP by its source tag or USGS_* names (logged). '3dep' in the name alone is a weak cue:
    it is warned about and logged as WEAK, and refused outright when the horizontal CRS is
    projected in feet (a reprojected tile). Auto with nothing recorded and no 3DEP cue raises
    DemZError. A blank band unit is not metres: that is what zeroed a feet DEM (ground 1600
    read as 1600 m, pool at the top of dam in real metres, depth clipped to 0). An explicit
    setting is used as given.
    """
    return resolve_z(info, z_units)[0]


@gdal_exceptions()
def transform_points(points, src, dst):
    _, _, osr = _gdal()
    ct = osr.CoordinateTransformation(srs_from(src), srs_from(dst))
    out = []
    for x, y in points:
        p = ct.TransformPoint(float(x), float(y))
        out.append((p[0], p[1]))
    return out


def extent_in(path, dst_wkt):
    """The DEM's extent in dst_wkt (from its corners and edge midpoints)."""
    info = dem_info(path)
    x0, y0, x1, y1 = info["bounds"]
    pts = [(x, y) for x in np.linspace(x0, x1, 5) for y in np.linspace(y0, y1, 5)]
    q = transform_points(pts, info["wkt"], dst_wkt) if info["wkt"] else pts
    xs = [p[0] for p in q]
    ys = [p[1] for p in q]
    return (min(xs), min(ys), max(xs), max(ys))


@gdal_exceptions()
def read_window(path, bounds, cell, dst_wkt, z_units="auto", resample="bilinear"):
    """The DEM warped onto a north-up grid of `cell` m covering `bounds` (metres, dst_wkt); no-data is NaN; z in
    metres. Read with PAM off; nothing is written beside the source."""
    gdal, _, _ = _gdal()
    xmin, ymin, xmax, ymax = bounds
    nx = max(int(round((xmax - xmin) / cell)), 1)
    ny = max(int(round((ymax - ymin) / cell)), 1)
    xmax, ymin = xmin + nx * cell, ymax - ny * cell
    info = dem_info(path)
    factor, how = resolve_z(info, z_units)
    with pam_off():
        src = gdal.OpenEx(path, gdal.OF_RASTER | gdal.OF_READONLY)
        out = gdal.Warp("", src, format="MEM", outputBounds=(xmin, ymin, xmax, ymax), width=nx, height=ny,
                        dstSRS=dst_wkt, resampleAlg=resample, dstNodata=NODATA, outputType=gdal.GDT_Float64,
                        multithread=False)
        a = out.GetRasterBand(1).ReadAsArray().astype(float)
        nod = out.GetRasterBand(1).GetNoDataValue()
        out = src = None
    bad = ~np.isfinite(a) | (a <= NODATA + 1)
    if nod is not None:
        bad |= a == nod
    a = np.where(bad, np.nan, a * factor)
    g = Grid(a, xmin, ymax, cell)
    g.z_how = how
    g.z_to_m = factor
    return g


@gdal_exceptions()
def write_tif(path, grid_or_array, wkt, ref=None, nodata=NODATA):
    """A float32 GeoTIFF (no-data -9999); `ref` gives the georeferencing when an array is passed."""
    gdal, _, _ = _gdal()
    g = grid_or_array if isinstance(grid_or_array, Grid) else ref.like(grid_or_array)
    a = np.where(np.isfinite(g.data), g.data, nodata).astype(np.float32)
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    tmp = path + ".part.tif"
    with pam_off():
        drv = gdal.GetDriverByName("GTiff")
        ds = drv.Create(tmp, g.nx, g.ny, 1, gdal.GDT_Float32, options=["COMPRESS=DEFLATE", "TILED=YES"])
        ds.SetGeoTransform(g.gt())
        ds.SetProjection(wkt)
        b = ds.GetRasterBand(1)
        b.SetNoDataValue(nodata)
        b.WriteArray(a)
        ds.FlushCache()
        ds = None
    os.replace(tmp, path)
    return path


@gdal_exceptions()
def read_tif(path):
    """(Grid, wkt) of a GeoTIFF (north-up), no-data as NaN, read with PAM off."""
    gdal, _, _ = _gdal()
    with pam_off():
        ds = gdal.OpenEx(path, gdal.OF_RASTER | gdal.OF_READONLY)
        gt = ds.GetGeoTransform()
        b = ds.GetRasterBand(1)
        a = b.ReadAsArray().astype(float)
        nod = b.GetNoDataValue()
        wkt = ds.GetProjection()
        ds = None
    if nod is not None:
        a[a == nod] = np.nan
    return Grid(a, gt[0], gt[3], gt[1]), wkt


@gdal_exceptions()
def polygonize(path, classes, ref, wkt, layer="flood", field="class", labels=None):
    """Polygons of an integer class grid (0 = none) written to a new GeoJSON (in the model CRS, the 'crs'
    member set). `labels` maps a class to a text attribute."""
    gdal, ogr, osr = _gdal()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    mem = gdal.GetDriverByName("MEM").Create("", ref.nx, ref.ny, 1, gdal.GDT_Int16)
    mem.SetGeoTransform(ref.gt())
    mem.SetProjection(wkt)
    band = mem.GetRasterBand(1)
    band.WriteArray(np.asarray(classes, dtype=np.int16))
    band.SetNoDataValue(0)
    tmp = path + ".part"
    if os.path.exists(tmp):
        os.remove(tmp)
    drv = ogr.GetDriverByName("GeoJSON")
    ds = drv.CreateDataSource(tmp)
    s = srs_from(wkt)
    lyr = ds.CreateLayer(layer, srs=s, geom_type=ogr.wkbPolygon, options=["RFC7946=NO", "WRITE_NAME=NO"])
    lyr.CreateField(ogr.FieldDefn(field, ogr.OFTInteger))
    if labels:
        fd = ogr.FieldDefn("label", ogr.OFTString)
        lyr.CreateField(fd)
    gdal.Polygonize(band, band, lyr, 0, [], callback=None)
    if labels:
        lyr.ResetReading()
        for f in lyr:
            f.SetField("label", str(labels.get(f.GetField(field), "")))
            lyr.SetFeature(f)
    ds = None
    mem = None
    os.replace(tmp, path)
    return path


def read_geojson_coords(path, kind=None):
    """The coordinates of a GeoJSON file's first feature (lon/lat for EPSG:4326 files): a point -> (x, y), a line
    -> [(x, y), ...]; None when there is none."""
    try:
        with open(path, encoding="utf-8") as fh:
            gj = json.load(fh)
    except (OSError, ValueError):
        return None
    feats = gj.get("features") if gj.get("type") == "FeatureCollection" else [gj]
    for f in feats or []:
        g = (f or {}).get("geometry") or {}
        t, c = g.get("type"), g.get("coordinates")
        if not c:
            continue
        if t == "Point" and kind in (None, "point"):
            return (float(c[0]), float(c[1]))
        if t == "LineString" and kind in (None, "line"):
            return [(float(p[0]), float(p[1])) for p in c]
        if t == "MultiLineString" and kind in (None, "line"):
            from . import damfolder
            line, _note = damfolder.pick_dam_line([[p[:2] for p in part] for part in c], multi=True)
            if line:
                return line
    return None


def sample(grid, points_xy):
    """Grid values at (x, y) points (NaN outside)."""
    out = []
    for x, y in points_xy:
        r, c = grid.rc(x, y)
        out.append(float(grid.data[r, c]) if grid.inside(r, c) else float("nan"))
    return out
